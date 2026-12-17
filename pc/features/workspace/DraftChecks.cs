using System;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;

partial class Desktop {
    sealed partial class Workspace {
        void ChooseDraftExit(int button,bool cancelReview=false){
            Dispatcher.BeginInvoke(new Action(delegate{
                var sheet=OwnedWindows.Cast<Window>().Single();
                if(cancelReview)Dispatcher.BeginInvoke(new Action(delegate{
                    OwnedWindows.Cast<Window>().Single().DialogResult=false;
                }),DispatcherPriority.ApplicationIdle);
                var row=((StackPanel)sheet.Content).Children.OfType<WrapPanel>().Single();
                ((Button)row.Children[button]).RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
            }),DispatcherPriority.ApplicationIdle);
        }
        public void CheckDraftExit(){
            var destination=book.Save(null,"Destination","Friday meeting");
            try{
                editor.Text="Still here";
                ChooseDraftExit(2);Close();
                if(!IsVisible || !Dirty() || !unsaved.IsVisible)throw new Exception("Keep editing lost the draft");
                ChooseDraftExit(0);OpenNote(null);
                if(editor.Text!="Still here" || book.Find("").Count()!=1)throw new Exception("Missing title lost the draft");
                title.Text="Original";search.Text="friday";
                ChooseDraftExit(0);OpenSearchResult(destination);
                if(active!=book.Find("friday").Single() || editor.SelectedText!="Friday" ||
                    unsaved.IsVisible || book.Find("Original").Single().Body!="Still here")
                    throw new Exception("Saving before a switch lost the search or opened a stale note");
                editor.Text="Edited destination";
                ChooseDraftExit(0,true);OpenNote(null);
                if(!Dirty() || editor.Text!="Edited destination" || book.Find("friday").Single()!=active)
                    throw new Exception("Cancelling review lost the draft");
                ChooseDraftExit(1);OpenNote(null);
                if(Dirty() || active!=null || book.Find("friday").Count()!=1)
                    throw new Exception("Discard modified saved notes");
            }finally{active=null;editor.Clear();title.Clear();}
        }
    }
    Task Check_DraftExit(){
        string folder=Path.Combine(Path.GetTempPath(),"draft-check-"+Guid.NewGuid().ToString("N"));
        try{
            using(var book=new Notebook(folder)){
                var room=new Workspace(this,book,null,true){ShowActivated=false};
                try{room.Show();room.UpdateLayout();room.CheckDraftExit();}
                finally{room.Close();}
            }
        }finally{
            foreach(var file in new[]{"workspace.dat","workspace.dat.lock"})File.Delete(Path.Combine(folder,file));
            if(Directory.Exists(folder))Directory.Delete(folder);
        }
        return Task.FromResult(true);
    }
}
