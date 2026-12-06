namespace PonteAI.Core.Commands;

public interface ICommandPolicy
{
    void Validate(string script);
}
