using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;

// Bounded read-only jobs in separate processes under the current user.
// No shell commands, model calls, desktop input, clipboard or temporary exports.
static class ProjectReader {
    static string Encode(string s){return Convert.ToBase64String(Encoding.UTF8.GetBytes(s));}
    static string Decode(string s){return Encoding.UTF8.GetString(Convert.FromBase64String(s));}
    static readonly string[] names={"Evidence","Check Excel","Actions and risks"};
    public static string Name(int job){return names[job];}
    public static int Child(){
        try{
            if(!Console.IsInputRedirected || !Console.IsOutputRedirected)return 2;
            int job=Int32.Parse(Console.ReadLine());
            string path=Decode(Console.ReadLine()),query=Decode(Console.ReadLine());
            if(job<0 || job>=names.Length || query.Length>160 || !Path.IsPathRooted(path))return 2;
            var vault=new ProjectVault(Directory.GetParent(Path.GetDirectoryName(path)).FullName);
            var v=vault.Load(path);var stop=CancellationToken.None;
            string output;
            if(job==2){
                var report=ProjectBrief.Build(v,query,"",stop);
                output=report.Coverage+"\r\n"+String.Join("\r\n\r\n",report.Items
                    .Where(c=>c.Topic=="Next steps" || c.Topic=="Risks to review")
                    .Select(c=>c.Topic+"   /   "+c.Source+"\r\n"+c.Text));
            }else{
                var index=ProjectEvidence.Read(v,stop);
                output=index.Coverage()+"\r\n"+(job==1?WorkbookAudit.Summary(index,WorkbookAudit.Review(index,stop)):
                    String.Join("\r\n\r\n",(query==""?index.Lines.AsEnumerable():index.Search(query))
                        .Take(12).Select(h=>h.Citation+"\r\n"+h.Text)));
            }
            Console.Write(Encode(output.Length>30000?output.Substring(0,29990)+"\r\nTrimmed":output));return 0;
        }catch(Exception){return 1;}
    }
    public static async Task<string> Read(int job,string path,string query,CancellationToken stop){
        stop.ThrowIfCancellationRequested();
        var exe=typeof(ProjectReader).Assembly.Location;
        using(var limit=CancellationTokenSource.CreateLinkedTokenSource(stop))
        using(var child=new Process{StartInfo=new ProcessStartInfo(exe,"--project-reader"){
                UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true}}){
            limit.CancelAfter(60000);
            child.Start();
            using(limit.Token.Register(delegate{try{if(!child.HasExited)child.Kill();}catch(Exception){}})){
                try{
                    child.StandardInput.WriteLine(job);
                    child.StandardInput.WriteLine(Encode(path));
                    child.StandardInput.WriteLine(Encode(query));
                    child.StandardInput.Close();
                    string text=await child.StandardOutput.ReadToEndAsync().ConfigureAwait(false);
                    await Task.Run(()=>child.WaitForExit()).ConfigureAwait(false);
                    limit.Token.ThrowIfCancellationRequested();
                    if(child.ExitCode!=0)throw new IOException("Reader failed.");
                    return Decode(text);
                }finally{try{if(!child.HasExited)child.Kill();}catch(Exception){}}
            }
        }
    }
}

partial class Desktop {
    async Task Check_ProjectReader(){
        string home=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N"));
        try{
            var version=new ProjectVault.Version{Root=home};
            version.Files["one.md"]=Encoding.UTF8.GetBytes("Austin\nDeadline Friday\nRisk pending");
            string path=new ProjectVault(home).Save(version);
            var jobs=Enumerable.Range(0,3).Select(i=>ProjectReader.Read(i,path,"Austin",CancellationToken.None)).ToArray();
            var results=await Task.WhenAll(jobs);
            if(!results[0].Contains("Austin") || !results[1].Contains("0 sheets") || !results[2].Contains("Friday"))
                throw new Exception("Reader results");
        }finally{if(Directory.Exists(home))Directory.Delete(home,true);}
    }
    sealed partial class Workspace {
        sealed partial class ProjectDesk {
            async void StartReaders(){
                if(work!=null || current==null)return;
                string file=paths[versions.SelectedIndex],words=query.Text.Trim();
                work=new CancellationTokenSource();
                var token=work.Token;
                versions.IsEnabled=tools.IsEnabled=options.IsEnabled=false;
                cancel.Visibility=Visibility.Visible;
                string[] results={"Working","Working","Working"};
                Action display=()=>Report(String.Join("\r\n\r\n",results.Select((s,i)=>ProjectReader.Name(i)+"\r\n"+s)),
                    Path.GetFileNameWithoutExtension(file)+"   ·   "+results.Count(s=>s=="Working")+" running");
                try{
                    display();
                    await Task.WhenAll(Enumerable.Range(0,3).Select(async i=>{
                        try{results[i]=await ProjectReader.Read(i,file,words,token);}
                        catch(Exception){results[i]=token.IsCancellationRequested?"Stopped":"Failed or timed out";}
                        display();
                    }));
                }finally{
                    versions.IsEnabled=tools.IsEnabled=options.IsEnabled=true;cancel.Visibility=Visibility.Collapsed;
                    work.Dispose();work=null;
                }
            }
        }
    }
}
