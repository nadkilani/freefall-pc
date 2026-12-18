#if WORKSPACE_PREVIEW
using System;
using System.IO;
using System.Windows;

// A separate entry point. Never route through the normal single-instance
// handler, desktop integrations, provider profiles or startup registration.
static class WorkspacePreview {
    [STAThread] static int Main(string[] args){
        if(args.Length==1 && args[0]=="--project-reader")return ProjectReader.Child();
        bool check=args.Length==1 && args[0]=="--check";
        try{return Desktop.Preview(check);}
        catch(Exception error){
            if(check)File.WriteAllText("preview.log",error.ToString());
            else MessageBox.Show("Could not open the preview. Close other previews and check your local data folder.","Jump Master");
            return 1;
        }
    }
}
partial class Desktop {
    public static int Preview(bool check){
        string folder=check?Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N")):
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"JumpMasterPreview");
        var app=new Application{ShutdownMode=ShutdownMode.OnMainWindowClose};
        var host=new Desktop(check,true);
        try{
            using(var book=new Notebook(folder)){
                var room=new Workspace(host,book,null,true);
                app.MainWindow=room;
                if(check)room.ContentRendered+=delegate{
                    room.Dispatcher.BeginInvoke(new Action(delegate{
                        try{room.CheckWalkthrough();File.WriteAllText("preview.log","Passed");app.Shutdown(0);}
                        catch(Exception e){File.WriteAllText("preview.log",e.ToString());app.Shutdown(1);}
                    }));
                };
                return app.Run(room);
            }
        }finally{
            host.tray.Dispose();
            if(check && Directory.Exists(folder)){
                File.Delete(Path.Combine(folder,"workspace.dat"));
                File.Delete(Path.Combine(folder,"workspace.dat.lock"));
                Directory.Delete(folder);
            }
        }
    }
}
#endif
