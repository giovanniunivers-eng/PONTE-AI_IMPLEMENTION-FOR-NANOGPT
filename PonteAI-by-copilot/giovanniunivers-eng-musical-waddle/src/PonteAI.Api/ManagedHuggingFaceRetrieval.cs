using System.Diagnostics;
using System.Text;
using System.Text.Json;

namespace PonteAI.Api;

public sealed class ManagedHuggingFaceRetrieval
{
    private const int MaximumSourceBytes = 128 * 1024;
    private const int MaximumSourceCharacters = 32_000;
    private const int MaximumQueryCharacters = 20_000;
    private const int MaximumResponseBytes = 4 * 1024 * 1024;
    private const int PassageLength = 1_200;
    private const int PassageOverlap = 120;
    private const int ResultCount = 3;
    private const int QwenDimensions = 1_024;

    private readonly string _userDirectory;
    private readonly string? _pythonExecutable;

    public ManagedHuggingFaceRetrieval() : this(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile))
    {
    }

    internal ManagedHuggingFaceRetrieval(string userDirectory, string? pythonExecutable = null)
    {
        _userDirectory = userDirectory;
        _pythonExecutable = pythonExecutable;
    }

    public async Task<string> RetrieveAsync(string query, string sourcePath, CancellationToken cancellationToken = default)
    {
        cancellationToken.ThrowIfCancellationRequested();
        if (string.IsNullOrWhiteSpace(query) || query.Length > MaximumQueryCharacters)
        {
            throw new ArgumentException("L'incarico deve contenere da 1 a 20.000 caratteri.", nameof(query));
        }

        var source = await ReadLocalTextAsync(sourcePath, cancellationToken).ConfigureAwait(false);
        var passages = SplitPassages(source);
        var scriptPath = Path.Combine(_userDirectory, "Documents", "Interpreter-Tools", "hf_endpoints.py");
        if (!File.Exists(scriptPath))
        {
            throw new FileNotFoundException("Il wrapper locale degli endpoint Hugging Face non è disponibile.");
        }

        var configurationPath = Path.Combine(_userDirectory, ".openinterpreter", "hf_endpoints.json");
        // Allow the wrapper to read the validated configuration while preventing edits during its run.
        await using var configuration = File.Open(configurationPath, FileMode.Open, FileAccess.Read, FileShare.Read);
        await ValidateConfigurationAsync(configuration, cancellationToken).ConfigureAwait(false);
        var python = _pythonExecutable ?? FindPython();
        var temporary = Directory.CreateTempSubdirectory("PonteAI-retrieval-");
        var inputPath = Path.Combine(temporary.FullName, "input.json");
        var outputPath = Path.Combine(temporary.FullName, "embeddings.json");
        try
        {
            await using (var input = File.Open(inputPath, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                await JsonSerializer.SerializeAsync(input, new
                {
                    input = new[] { query.Trim() }.Concat(passages).ToArray(),
                    encoding_format = "float"
                }, cancellationToken: cancellationToken).ConfigureAwait(false);
            }

            await RunWrapperAsync(python, scriptPath, inputPath, outputPath, cancellationToken).ConfigureAwait(false);
            await using var output = File.Open(outputPath, FileMode.Open, FileAccess.Read, FileShare.Read);
            if (output.Length > MaximumResponseBytes)
            {
                throw new InvalidDataException("La risposta degli embedding supera il limite previsto.");
            }

            using var response = await JsonDocument.ParseAsync(output, cancellationToken: cancellationToken).ConfigureAwait(false);
            var vectors = ReadEmbeddings(response.RootElement, passages.Count + 1);
            return string.Join("\n\n", passages
                .Select((passage, index) => (Passage: passage, Score: Cosine(vectors[0], vectors[index + 1])))
                .OrderByDescending(result => result.Score)
                .Select(result => result.Passage)
                .Distinct(StringComparer.Ordinal)
                .Take(ResultCount));
        }
        finally
        {
            File.Delete(inputPath);
            File.Delete(outputPath);
            temporary.Delete();
        }
    }

    private static async Task<string> ReadLocalTextAsync(string sourcePath, CancellationToken cancellationToken)
    {
        if (string.IsNullOrWhiteSpace(sourcePath) || !Path.IsPathFullyQualified(sourcePath))
        {
            throw new ArgumentException("Indicare il percorso assoluto di un file di testo locale.", nameof(sourcePath));
        }

        var fullPath = Path.GetFullPath(sourcePath);
        if (OperatingSystem.IsWindows() && (fullPath.StartsWith(@"\\", StringComparison.Ordinal)
            || new DriveInfo(Path.GetPathRoot(fullPath)!).DriveType == DriveType.Network))
        {
            throw new ArgumentException("Il file di testo deve essere su un'unità locale.", nameof(sourcePath));
        }
        if (Path.GetExtension(fullPath).ToLowerInvariant() is not (".txt" or ".md" or ".markdown"))
        {
            throw new ArgumentException("Selezionare un file di testo .txt o Markdown.", nameof(sourcePath));
        }

        await using var stream = new FileStream(fullPath, FileMode.Open, FileAccess.Read, FileShare.Read, 4096, useAsync: true);
        if (stream.Length > MaximumSourceBytes)
        {
            throw new InvalidDataException("Il file di testo supera il limite di 128 KiB.");
        }

        using var reader = new StreamReader(stream, new UTF8Encoding(false, throwOnInvalidBytes: true));
        string source;
        try
        {
            source = await reader.ReadToEndAsync(cancellationToken).ConfigureAwait(false);
        }
        catch (DecoderFallbackException ex)
        {
            throw new InvalidDataException("Salvare il file di testo in UTF-8 o in Unicode con BOM.", ex);
        }

        if (string.IsNullOrWhiteSpace(source) || source.Length > MaximumSourceCharacters
            || source.Any(character => char.IsControl(character) && !char.IsWhiteSpace(character)))
        {
            throw new InvalidDataException("Il file deve contenere testo valido per un massimo di 32.000 caratteri.");
        }
        return source.Trim();
    }

    private static List<string> SplitPassages(string source)
    {
        var passages = new List<string>();
        for (var start = 0; start < source.Length;)
        {
            var end = Math.Min(start + PassageLength, source.Length);
            if (end < source.Length)
            {
                var boundary = source.LastIndexOf('\n', end - 1, PassageLength / 3);
                if (boundary < 0)
                {
                    boundary = source.LastIndexOf(' ', end - 1, PassageLength / 3);
                }
                end = boundary >= 0 ? boundary + 1 : end;
                if (char.IsLowSurrogate(source[end]))
                {
                    end--;
                }
            }

            var passage = source[start..end].Trim();
            if (passage.Length != 0)
            {
                passages.Add(passage);
            }
            if (end == source.Length)
            {
                break;
            }

            start = end - PassageOverlap;
            if (char.IsLowSurrogate(source[start]))
            {
                start--;
            }
        }
        return passages;
    }

    private static async Task ValidateConfigurationAsync(Stream configuration, CancellationToken cancellationToken)
    {
        using var config = await JsonDocument.ParseAsync(configuration, cancellationToken: cancellationToken).ConfigureAwait(false);
        var root = config.RootElement;
        if (!TryGetObject(root, "exclusive_switching", out var switching)
            || !switching.TryGetProperty("enabled", out var enabled) || enabled.ValueKind != JsonValueKind.True
            || (switching.TryGetProperty("pause_after_request", out var pause) && pause.ValueKind != JsonValueKind.True)
            || !TryGetObject(root, "endpoints", out var endpoints)
            || !TryGetObject(endpoints, "embedding", out var endpoint)
            || !endpoint.TryGetProperty("model", out var model) || model.ValueKind != JsonValueKind.String
            || !model.ValueEquals("Qwen/Qwen3-Embedding-0.6B-GGUF")
            || (endpoint.TryGetProperty("enabled", out var textEnabled) && textEnabled.ValueKind != JsonValueKind.True))
        {
            throw new InvalidOperationException("La ricerca richiede Qwen3 testuale con alternanza esclusiva e pausa automatica.");
        }
    }

    private string FindPython()
    {
        var installed = Path.Combine(_userDirectory, ".cache", "codex-runtimes", "codex-primary-runtime",
            "dependencies", "python", "python.exe");
        if (File.Exists(installed))
        {
            return installed;
        }

        var path = Environment.GetEnvironmentVariable("PATH") ?? string.Empty;
        foreach (var entry in path.Split(Path.PathSeparator, StringSplitOptions.RemoveEmptyEntries))
        {
            var directory = entry.Trim().Trim('"');
            if (Path.IsPathFullyQualified(directory))
            {
                var candidate = Path.Combine(directory, "python.exe");
                if (File.Exists(candidate) && new FileInfo(candidate).Length != 0)
                {
                    return candidate;
                }
            }
        }
        throw new InvalidOperationException("Python locale non disponibile per il wrapper Hugging Face.");
    }

    private static async Task RunWrapperAsync(
        string python, string scriptPath, string inputPath, string outputPath, CancellationToken cancellationToken)
    {
        var start = new ProcessStartInfo(python)
        {
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardErrorEncoding = Encoding.UTF8,
            WorkingDirectory = Path.GetDirectoryName(scriptPath)!
        };
        foreach (var argument in new[] { "-E", "-s", "-B", "-X", "utf8", scriptPath,
            "embed", "--role", "text", "--json-file", inputPath, "--output", outputPath })
        {
            start.ArgumentList.Add(argument);
        }

        cancellationToken.ThrowIfCancellationRequested();
        using var process = Process.Start(start)
            ?? throw new InvalidOperationException("Impossibile avviare il wrapper Hugging Face.");
        var output = process.StandardOutput.BaseStream.CopyToAsync(Stream.Null);
        var error = process.StandardError.ReadToEndAsync();
        // Let the canonical wrapper reach its finally block and confirm the endpoint pause.
        await Task.WhenAll(process.WaitForExitAsync(), output, error).ConfigureAwait(false);
        if (process.ExitCode != 0)
        {
            var detail = await error.ConfigureAwait(false);
            if (detail.Contains("HTTP 401:", StringComparison.Ordinal)
                || detail.Contains("HTTP 403:", StringComparison.Ordinal)
                || detail.Contains("management_permission_denied_403:", StringComparison.Ordinal)
                || detail.Contains("endpoint_management_http_401", StringComparison.Ordinal))
            {
                throw new InvalidOperationException("Hugging Face ha rifiutato l'autorizzazione del wrapper.");
            }
            if (detail.Contains("HF_TOKEN assente nelle variabili", StringComparison.Ordinal))
            {
                throw new InvalidOperationException("La variabile utente o di processo HF_TOKEN non è disponibile.");
            }
            throw new InvalidOperationException("La ricerca Hugging Face non è riuscita. Verificare lo stato nel registro del wrapper.");
        }
        cancellationToken.ThrowIfCancellationRequested();
    }

    private static double[][] ReadEmbeddings(JsonElement response, int expectedCount)
    {
        const string invalid = "Il wrapper Hugging Face ha restituito embedding non validi.";
        if (response.ValueKind != JsonValueKind.Object || !response.TryGetProperty("data", out var rows)
            || rows.ValueKind != JsonValueKind.Array || rows.GetArrayLength() != expectedCount)
        {
            throw new InvalidDataException(invalid);
        }

        var vectors = new double[expectedCount][];
        foreach (var row in rows.EnumerateArray())
        {
            if (row.ValueKind != JsonValueKind.Object || !row.TryGetProperty("index", out var indexValue)
                || indexValue.ValueKind != JsonValueKind.Number || !indexValue.TryGetInt32(out var index)
                || index < 0 || index >= expectedCount || vectors[index] is not null
                || !row.TryGetProperty("embedding", out var values) || values.ValueKind != JsonValueKind.Array
                || values.GetArrayLength() != QwenDimensions)
            {
                throw new InvalidDataException(invalid);
            }

            var vector = new double[QwenDimensions];
            var component = 0;
            var magnitudeSquared = 0.0;
            foreach (var value in values.EnumerateArray())
            {
                if (value.ValueKind != JsonValueKind.Number || !value.TryGetDouble(out var number) || !double.IsFinite(number))
                {
                    throw new InvalidDataException(invalid);
                }
                vector[component++] = number;
                magnitudeSquared += number * number;
            }
            if (!double.IsFinite(magnitudeSquared) || magnitudeSquared == 0)
            {
                throw new InvalidDataException(invalid);
            }

            var magnitude = Math.Sqrt(magnitudeSquared);
            for (var i = 0; i < vector.Length; i++)
            {
                vector[i] /= magnitude;
            }
            vectors[index] = vector;
        }
        return vectors;
    }

    private static bool TryGetObject(JsonElement element, string property, out JsonElement value)
    {
        value = default;
        return element.ValueKind == JsonValueKind.Object && element.TryGetProperty(property, out value)
            && value.ValueKind == JsonValueKind.Object;
    }

    private static double Cosine(double[] left, double[] right)
    {
        var result = 0.0;
        for (var i = 0; i < left.Length; i++)
        {
            result += left[i] * right[i];
        }
        return result;
    }
}
