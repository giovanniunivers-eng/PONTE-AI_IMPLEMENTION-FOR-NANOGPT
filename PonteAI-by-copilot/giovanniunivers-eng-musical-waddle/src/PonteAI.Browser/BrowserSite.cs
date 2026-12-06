using System.Text.RegularExpressions;

namespace PonteAI.Browser;

public sealed record BrowserSite(
    string Name,
    string Url,
    string InputSelector,
    string SendSelector,
    string ResponseSelector,
    string ConversationSelector,
    string? BusySelector = null,
    string? ConversationUrlPattern = null)
{
    public string? GetUrlConversation(string url)
    {
        if (string.IsNullOrEmpty(ConversationUrlPattern)
            || !Uri.TryCreate(Url, UriKind.Absolute, out var expected)
            || !Uri.TryCreate(url, UriKind.Absolute, out var current)
            || expected.Scheme != Uri.UriSchemeHttps
            || current.Scheme != Uri.UriSchemeHttps
            || !string.Equals(expected.IdnHost, current.IdnHost, StringComparison.OrdinalIgnoreCase)
            || expected.Port != current.Port
            || !string.IsNullOrEmpty(current.UserInfo))
        {
            return null;
        }

        return Regex.IsMatch(
            current.AbsolutePath,
            ConversationUrlPattern,
            RegexOptions.CultureInvariant,
            TimeSpan.FromSeconds(1))
            ? current.GetLeftPart(UriPartial.Path)
            : null;
    }
}

public sealed record BrowserReply(string Text)
{
    public string? ConversationUrl { get; init; }
}

public sealed record BrowserChatSnapshot(
    string Url,
    string Title,
    string Conversation,
    string LatestAssistantMessage,
    bool IsComplete,
    string? LatestAssistantHtml = null);

public sealed record BrowserPageSelection(
    Guid Id,
    int TabNumber,
    string SiteName,
    string Title,
    string Conversation,
    string Url)
{
    public string DisplayName
    {
        get
        {
            var path = Uri.TryCreate(Url, UriKind.Absolute, out var uri) ? uri.AbsolutePath : Url;
            return $"Scheda {TabNumber} | {SiteName} — {Title} | {path}";
        }
    }
}

public sealed record BrowserProposalContext(
    Guid Id,
    Guid SelectionId,
    string Url,
    string Conversation,
    string MessageFingerprint,
    PonteAI.Core.Commands.PredefinedOperation Operation);

public sealed record BrowserProposal(
    BrowserProposalContext Context,
    string AssistantMessage,
    string PreviewScript);

public interface IBrowserChatTab
{
    Guid Id { get; }
    string SiteName { get; }
    string CurrentUrl { get; }
    Task<BrowserChatSnapshot> CaptureAsync(bool waitForComplete, CancellationToken cancellationToken = default);
    Task SendTextAsync(
        string text,
        string expectedUrl,
        string expectedConversation,
        CancellationToken cancellationToken = default);
}

public interface IBrowserChatTabProvider
{
    Task<IReadOnlyList<IBrowserChatTab>> GetTabsAsync();
}
