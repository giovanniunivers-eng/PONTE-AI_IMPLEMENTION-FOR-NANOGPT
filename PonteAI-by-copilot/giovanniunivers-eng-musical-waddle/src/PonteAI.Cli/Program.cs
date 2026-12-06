using System.Text;
using PonteAI.Api;
using PonteAI.Cli;

if (args is ["chat", ..])
{
    Console.InputEncoding = Encoding.UTF8;
    Console.OutputEncoding = Encoding.UTF8;
}

return await ProjectCli.RunAsync(args, new ProjectTaskRunner(), Console.Out, Console.Error);
