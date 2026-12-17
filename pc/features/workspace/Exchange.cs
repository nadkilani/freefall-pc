using System;
using System.IO;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

partial class Desktop {
    sealed partial class Workspace {
        void ImportRecipe(Window parent,TextBlock info){
            var pick=new OpenFileDialog{Filter="Text recipe|*.txt",DereferenceLinks=false};
            if(pick.ShowDialog(parent)!=true)return;
            try{
                var lesson=RecipeFormat.Parse(LocalText.Decode(LocalText.Read(pick.FileName)));
                var view=Sheet("Review recipe");view.Owner=parent;
                var pane=new DockPanel{Margin=Theme.WindowPad};view.Content=pane;
                DockTop(pane,Ui.Text("Review recipe",Theme.SayLarge,Token.Ink));
                DockTop(pane,Ui.FactLine("These rules can only edit draft text. Check the source and every step. Import does not run the recipe."));
                var name=Ui.TextField("Recipe name",60);name.Text=lesson.Name;
                DockTop(pane,Ui.Field("Recipe name",name));
                var save=Ui.Primary("Import recipe","Save without running",delegate{view.DialogResult=true;});
                DockPanel.SetDock(save,Dock.Bottom);pane.Children.Add(save);
                pane.Children.Add(ReadBox("Imported rules",lesson.Describe()));
                if(view.ShowDialog()!=true)return;
                lesson.Name=name.Text.Trim();book.RememberLesson(lesson);
                parent.Close();Tell("Recipe imported. Choose recipes to rehearse it.");
            }catch(Exception){info.Text="Could not import. Check the format, name and storage.";}
        }
        void ExportRecipe(Window view,Notebook.Lesson lesson,TextBlock info){
            if(!Confirm(view,"Export these rules as plain text? The name and all captured text will be readable outside the workspace."))return;
            try{
                var text=RecipeFormat.Export(lesson);
                var save=new SaveFileDialog{Filter="Text recipe|*.txt",DefaultExt=".txt",FileName="recipe.txt",AddExtension=true};
                if(save.ShowDialog(view)!=true)return;
                if(!String.Equals(Path.GetExtension(save.FileName),".txt",StringComparison.OrdinalIgnoreCase))
                    throw new IOException();
                var bytes=Encoding.UTF8.GetBytes(text);
                using(var file=new FileStream(save.FileName,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                    file.Write(bytes,0,bytes.Length);file.Flush(true);
                }
                info.Text="Saved a plain text copy. Nothing was sent.";
            }catch(Exception){info.Text="Could not export. Choose a new file name and check the recipe size.";}
        }
    }
}
