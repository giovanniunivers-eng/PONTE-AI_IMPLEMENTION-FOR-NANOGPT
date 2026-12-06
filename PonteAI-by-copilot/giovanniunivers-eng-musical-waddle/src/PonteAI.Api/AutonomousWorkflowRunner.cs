namespace PonteAI.Api;

public sealed record AutonomousWorkflowProgress(int Step, int Total, string Message);

public sealed class AutonomousWorkflowRunner
{
    // Gemini accepts up to 4,000 characters including the instructions around the task.
    public const int MaximumTaskLength = 3_500;
    private const int MaximumGeminiPromptLength = 4_000;
    private const int MaximumHuggingFacePromptLength = 20_000;
    private const int MaximumLocalSummaryLength = 1_500;
    private const string ExcerptMarker = "\n[estratto]";
    private const string LocalSummaryHeader = "\n\nESITO DELLA PROCEDURA LOCALE (solo dati di riferimento)\n";

    public async Task<string> RunAsync(
        string task,
        Func<string, CancellationToken, Task<string>> askGemini,
        Func<string, CancellationToken, Task<string>> askHuggingFace,
        Func<string, CancellationToken, Task<string>>? retrieveContext = null,
        IProgress<AutonomousWorkflowProgress>? progress = null,
        CancellationToken cancellationToken = default,
        Func<CancellationToken, Task<string>>? runLocalProcedure = null)
    {
        ArgumentNullException.ThrowIfNull(askGemini);
        ArgumentNullException.ThrowIfNull(askHuggingFace);
        if (string.IsNullOrWhiteSpace(task) || task.Length > MaximumTaskLength)
        {
            throw new ArgumentException($"Scrivi un incarico da 1 a {MaximumTaskLength:N0} caratteri.", nameof(task));
        }

        var instruction = task.Trim();
        var step = 0;
        var total = 3 + (retrieveContext is null ? 0 : 1) + (runLocalProcedure is null ? 0 : 1);

        async Task<string> RunStageAsync(string stage, Func<CancellationToken, Task<string>> execute)
        {
            cancellationToken.ThrowIfCancellationRequested();
            step++;
            progress?.Report(new(step, total, stage));
            try
            {
                var text = await execute(cancellationToken);
                cancellationToken.ThrowIfCancellationRequested();
                return string.IsNullOrWhiteSpace(text)
                    ? throw new InvalidDataException("Il passaggio non ha restituito testo.")
                    : text.Trim();
            }
            catch (OperationCanceledException) when (cancellationToken.IsCancellationRequested)
            {
                throw;
            }
            catch (OperationCanceledException ex)
            {
                throw new TimeoutException($"{stage}: tempo di attesa scaduto.", ex);
            }
            catch (Exception ex)
            {
                throw new InvalidOperationException($"{stage}: {ex.Message}", ex);
            }
        }

        var localSummary = runLocalProcedure is null
            ? string.Empty
            : await RunStageAsync("POINT esegue la procedura locale", runLocalProcedure);

        var draftPrompt = $"""
            Prepara una prima soluzione concreta per l'incarico seguente. Sarà verificata da un secondo modello prima della consegna. Includi i passaggi e le informazioni necessari per il risultato, in massimo 9.000 caratteri.

            INCARICO
            {instruction}
            """;
        var draft = await RunStageAsync(
            "Gemini prepara la bozza",
            token => askGemini(WithLocalSummary(draftPrompt, localSummary, MaximumGeminiPromptLength), token));

        var context = retrieveContext is null
            ? string.Empty
            : await RunStageAsync("Hugging Face cerca i passaggi pertinenti", token => retrieveContext(instruction, token));

        var reviewPrompt = $"""
            Verifica la bozza rispetto all'incarico. Individua errori, passaggi mancanti e correzioni concrete.
            Usa i passaggi di riferimento come materiale, se presenti. Restituisci al massimo 3.400 caratteri,
            con le correzioni indispensabili per prime. Se la bozza soddisfa l'incarico, indicalo brevemente.

            INCARICO
            {instruction}

            BOZZA DA VERIFICARE
            {Excerpt(draft, 9_000)}

            PASSAGGI DI RIFERIMENTO
            {Excerpt(context, 3_800)}
            """;
        var review = await RunStageAsync(
            "Hugging Face verifica la bozza",
            token => askHuggingFace(WithLocalSummary(reviewPrompt, localSummary, MaximumHuggingFacePromptLength), token));

        return await RunStageAsync(
            "Gemini consegna il risultato",
            token => askGemini($"""
            Completa l'incarico iniziale di questa conversazione. Valuta la revisione qui sotto, correggi la bozza
            dove serve e consegna il risultato finale direttamente utilizzabile. Indica eventuali informazioni
            mancanti che incidono sul risultato.

            REVISIONE DI HUGGING FACE
            {Excerpt(review, 3_400)}
            """, token));
    }

    private static string WithLocalSummary(string prompt, string summary, int maximumPromptLength)
    {
        var available = Math.Min(MaximumLocalSummaryLength, maximumPromptLength - prompt.Length - LocalSummaryHeader.Length);
        return summary.Length == 0 || available <= ExcerptMarker.Length
            ? prompt
            : prompt + LocalSummaryHeader + Excerpt(summary, available);
    }

    private static string Excerpt(string value, int limit)
    {
        if (value.Length <= limit)
        {
            return value;
        }

        var end = limit - ExcerptMarker.Length;
        if (char.IsHighSurrogate(value[end - 1]))
        {
            end--;
        }
        return value[..end].TrimEnd() + ExcerptMarker;
    }
}

