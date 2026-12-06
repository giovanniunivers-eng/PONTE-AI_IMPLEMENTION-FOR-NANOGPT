using Microsoft.Data.Sqlite;

namespace PonteAI.Core.Commands;

public sealed class SqliteAuditStore(string databasePath) : IAuditStore
{
    private string ConnectionString => new SqliteConnectionStringBuilder
    {
        DataSource = databasePath,
        Mode = SqliteOpenMode.ReadWriteCreate
    }.ToString();

    public async Task InitializeAsync(CancellationToken cancellationToken)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(databasePath)!);
        await using var connection = new SqliteConnection(ConnectionString);
        await connection.OpenAsync(cancellationToken);
        await using var command = connection.CreateCommand();
        command.CommandText = """
            CREATE TABLE IF NOT EXISTS command_audit (
                id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                script TEXT NOT NULL,
                decision TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                output TEXT,
                exit_code INTEGER,
                predefined_operation INTEGER
            );
            """;
        await command.ExecuteNonQueryAsync(cancellationToken);

        command.CommandText = "PRAGMA table_info(command_audit);";
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        var hasPredefinedOperation = false;
        while (await reader.ReadAsync(cancellationToken))
        {
            hasPredefinedOperation |= reader.GetString(1) == "predefined_operation";
        }

        await reader.DisposeAsync();
        if (!hasPredefinedOperation)
        {
            command.CommandText = "ALTER TABLE command_audit ADD COLUMN predefined_operation INTEGER;";
            await command.ExecuteNonQueryAsync(cancellationToken);
        }
    }

    public async Task AppendAsync(CommandAuditEntry entry, CancellationToken cancellationToken)
    {
        await using var connection = new SqliteConnection(ConnectionString);
        await connection.OpenAsync(cancellationToken);
        await using var command = connection.CreateCommand();
        command.CommandText = """
            INSERT INTO command_audit
                (id, source, script, decision, created_at, updated_at, output, exit_code, predefined_operation)
            VALUES
                ($id, $source, $script, $decision, $createdAt, $updatedAt, $output, $exitCode, $operation)
            ON CONFLICT(id) DO UPDATE SET
                script = excluded.script,
                decision = excluded.decision,
                updated_at = excluded.updated_at,
                output = excluded.output,
                exit_code = excluded.exit_code;
            """;
        command.Parameters.AddWithValue("$id", entry.Id.ToString("D"));
        command.Parameters.AddWithValue("$source", entry.Source);
        command.Parameters.AddWithValue("$script", entry.Script);
        command.Parameters.AddWithValue("$decision", entry.Decision);
        command.Parameters.AddWithValue("$createdAt", entry.CreatedAt.ToString("O"));
        command.Parameters.AddWithValue("$updatedAt", entry.UpdatedAt.ToString("O"));
        command.Parameters.AddWithValue("$output", (object?)entry.Output ?? DBNull.Value);
        command.Parameters.AddWithValue("$exitCode", (object?)entry.ExitCode ?? DBNull.Value);
        command.Parameters.AddWithValue("$operation", entry.PredefinedOperation is { } operation
            ? (int)operation
            : DBNull.Value);
        await command.ExecuteNonQueryAsync(cancellationToken);
    }

    public async Task<IReadOnlyList<CommandAuditEntry>> GetRecentAsync(
        int count,
        CancellationToken cancellationToken)
    {
        await using var connection = new SqliteConnection(ConnectionString);
        await connection.OpenAsync(cancellationToken);
        await using var command = connection.CreateCommand();
        command.CommandText = """
            SELECT id, source, script, decision, created_at, updated_at, output, exit_code, predefined_operation
            FROM command_audit
            ORDER BY updated_at DESC
            LIMIT $count;
            """;
        command.Parameters.AddWithValue("$count", Math.Clamp(count, 1, 500));
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        var entries = new List<CommandAuditEntry>();
        while (await reader.ReadAsync(cancellationToken))
        {
            entries.Add(new CommandAuditEntry(
                Guid.Parse(reader.GetString(0)),
                reader.GetString(1),
                reader.GetString(2),
                reader.GetString(3),
                DateTimeOffset.Parse(reader.GetString(4)),
                DateTimeOffset.Parse(reader.GetString(5)),
                reader.IsDBNull(6) ? null : reader.GetString(6),
                reader.IsDBNull(7) ? null : reader.GetInt32(7),
                reader.IsDBNull(8) ? null : (PredefinedOperation)reader.GetInt32(8)));
        }

        return entries;
    }

    public async Task<IReadOnlyList<CommandAuditEntry>> GetPendingAsync(CancellationToken cancellationToken)
    {
        await using var connection = new SqliteConnection(ConnectionString);
        await connection.OpenAsync(cancellationToken);
        await using var command = connection.CreateCommand();
        command.CommandText = """
            SELECT id, source, script, decision, created_at, updated_at, output, exit_code, predefined_operation
            FROM command_audit
            WHERE decision = $pending
            ORDER BY created_at;
            """;
        command.Parameters.AddWithValue("$pending", nameof(CommandState.PendingApproval));
        await using var reader = await command.ExecuteReaderAsync(cancellationToken);
        var entries = new List<CommandAuditEntry>();
        while (await reader.ReadAsync(cancellationToken))
        {
            entries.Add(new CommandAuditEntry(
                Guid.Parse(reader.GetString(0)),
                reader.GetString(1),
                reader.GetString(2),
                reader.GetString(3),
                DateTimeOffset.Parse(reader.GetString(4)),
                DateTimeOffset.Parse(reader.GetString(5)),
                reader.IsDBNull(6) ? null : reader.GetString(6),
                reader.IsDBNull(7) ? null : reader.GetInt32(7),
                reader.IsDBNull(8) ? null : (PredefinedOperation)reader.GetInt32(8)));
        }

        return entries;
    }
}
