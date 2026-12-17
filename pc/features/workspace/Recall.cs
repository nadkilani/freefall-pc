using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;

partial class Desktop {
    sealed partial class Workspace {
        void Recall(){
            var view=Sheet("Project recall");
            var pane=new DockPanel{Margin=Theme.WindowPad};view.Content=pane;
            DockTop(pane,Ui.Text("Project recall",Theme.SayLarge,Token.Ink));
            var paths=new List<string>();
            try{paths.AddRange(book.Sources(DateTime.UtcNow.Ticks));}
            catch(Exception){Tell("Could not read the source list.");return;}
            var help=Ui.FactLine("Choose up to 30 local text files. Search reads the current files only when you ask. Saving links keeps their paths for seven days.");
            DockTop(pane,help);
            var sources=Ui.Choice("Source paths",null);
            DockTop(pane,sources);
            var links=new WrapPanel();DockTop(pane,links);
            var query=Ui.TextField("Search within a line or file name",160);
            DockTop(pane,Ui.Field("Words in a line or file name",query));
            var tools=new WrapPanel();DockTop(pane,tools);
            var resultsPanel=new StackPanel();
            var info=Ui.Note("");
            DockPanel.SetDock(info,Dock.Bottom);pane.Children.Add(info);
            pane.Children.Add(ScrollArea(resultsPanel));
            var hits=new List<Tuple<CheckBox,SourceLine>>();
            string draftText=null;
            bool busy=false;
            CancellationTokenSource currentSearch=null;
            view.Closed+=delegate{if(currentSearch!=null)currentSearch.Cancel();};
            Action reset=delegate{resultsPanel.Children.Clear();hits.Clear();};
            Action refresh=delegate{
                reset();sources.Items.Clear();
                foreach(var path in paths)sources.Items.Add(path);
                if(paths.Count>0)sources.SelectedIndex=0;
                info.Text=paths.Count==0?"No files selected.":paths.Count+" files in this search.";
            };
            refresh();
            query.TextChanged+=delegate{reset();};
            links.Children.Add(Ui.Secondary("Choose files","Choose files",delegate{
                var picker=new OpenFileDialog{Filter="Documents|*.txt;*.md",Multiselect=true,DereferenceLinks=false,CheckFileExists=true};
                if(picker.ShowDialog(view)!=true)return;
                var next=paths.Concat(picker.FileNames).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
                if(next.Count>30){info.Text="Choose fewer files. The previous list has not changed.";return;}
                paths=next;refresh();info.Text="New selections stay here unless you save the links.";
            }));
            links.Children.Add(Ui.Plain("Save links","Remember these paths for seven days",delegate{
                if(!Confirm(view,"Remember the "+paths.Count+" selected paths for seven days? This replaces the saved list."))return;
                try{book.SetSources(paths,DateTime.UtcNow.AddDays(7).Ticks);info.Text="Saved paths. Contents are read again for each search.";}
                catch(Exception){info.Text="Could not save the paths.";}
            }));
            Action<bool> forget=all=>{
                if(!all && sources.SelectedIndex<0)return;
                try{
                    var remove=all?paths.ToArray():new[]{paths[sources.SelectedIndex]};
                    if(all)book.SetSources(new string[0],0);
                    else book.Unlink(remove[0]);
                    paths.RemoveAll(p=>remove.Contains(p));refresh();
                }catch(Exception){info.Text="Could not remove the saved links.";}
            };
            links.Children.Add(Ui.Plain("Remove","Remove selected link",delegate{forget(false);}));
            links.Children.Add(Ui.Plain("Forget all","Forget all links",delegate{if(Confirm(view,"Forget all source paths? Files and saved notes stay as they are."))forget(true);}));
            Action<SourceLine[],bool> review=async (selected,context)=>{
                if(busy)return;
                if(selected.Length==0){info.Text="Choose the lines to include.";return;}
                busy=true;links.IsEnabled=tools.IsEnabled=query.IsEnabled=resultsPanel.IsEnabled=false;
                var job=currentSearch=new CancellationTokenSource();
                try{
                    var text=await Task.Run(()=>context?selected[0].Context():SourceLine.Draft(selected,job.Token));
                    if(job.IsCancellationRequested || !view.IsVisible)return;
                    if(context){
                        var hit=selected[0];
                        var detail=Sheet("Source context");detail.Owner=view;
                        var column=new DockPanel{Margin=Theme.WindowPad};detail.Content=column;
                        DockTop(column,Ui.FactLine(hit.File));
                        DockTop(column,Ui.FactLine("Match on line "+hit.Line,"Nearby lines stay out of the draft"));
                        var close=Ui.Plain("Close","Close",delegate{detail.Close();});close.IsCancel=true;
                        DockPanel.SetDock(close,Dock.Bottom);column.Children.Add(close);
                        column.Children.Add(ReadBox("Source context",text));
                        detail.ShowDialog();
                    }else{
                        if(text.Length>32000){info.Text="Select fewer lines.";return;}
                        draftText=text;view.Close();
                    }
                }catch(OperationCanceledException){}
                catch(IOException){
                    reset();info.Text="A source changed or is unavailable. Search again to review current results.";
                }catch(Exception){
                    reset();info.Text="Could not verify these files. Check access and search again.";
                }finally{
                    currentSearch=null;job.Dispose();busy=false;
                    links.IsEnabled=tools.IsEnabled=query.IsEnabled=resultsPanel.IsEnabled=true;
                }
            };
            Action<bool> run=async agenda=>{
                if(busy || paths.Count==0)return;
                busy=true;links.IsEnabled=tools.IsEnabled=query.IsEnabled=false;reset();
                string terms=query.Text;
                info.Text="Reading the selected files on this PC.";
                var searchJob=currentSearch=new CancellationTokenSource();
                try{
                    var files=paths.ToArray();int missed=0;
                    var rows=await Task.Run(()=>SourceLine.Search(files,terms,agenda,out missed,searchJob.Token));
                    if(searchJob.IsCancellationRequested || !view.IsVisible)return;
                    foreach(var hit in rows){
                        var check=Ui.Toggle(hit.Caption);
                        check.Content=Ui.FactLine(hit.Caption);check.ToolTip=hit.File;
                        hits.Add(Tuple.Create(check,hit));
                        var detail=Ui.Note(hit.Text);detail.Margin=Theme.Below;
                        var row=new WrapPanel();
                        row.Children.Add(check);
                        row.Children.Add(Ui.Plain("Context","Show nearby lines for "+hit.Caption,delegate{review(new[]{hit},true);}));
                        resultsPanel.Children.Add(row);resultsPanel.Children.Add(detail);
                    }
                    info.Text=Ui.Facts(rows.Length+" matches shown",missed+" files skipped","Up to 20 per file and 60 total");
                }catch(OperationCanceledException){}
                catch(ArgumentException){info.Text="Enter up to twelve words or choose follow ups.";}
                catch(Exception){info.Text="Could not finish the search.";}
                finally{currentSearch=null;searchJob.Dispose();busy=false;links.IsEnabled=tools.IsEnabled=query.IsEnabled=true;}
            };
            query.PreviewKeyDown+=(sender,e)=>{
                if(e.Key==System.Windows.Input.Key.Enter){e.Handled=true;run(false);}
            };
            tools.Children.Add(Ui.Secondary("Search","Search files",delegate{run(false);}));
            tools.Children.Add(Ui.Secondary("Follow ups","Find lines about actions and meetings",delegate{run(true);}));
            tools.Children.Add(Ui.Plain("Draft selected","Draft from selected lines",delegate{
                var selected=hits.Where(h=>h.Item1.IsChecked==true).Select(h=>h.Item2).ToArray();
                review(selected,false);
            }));
            view.ShowDialog();
            if(draftText!=null)Draft("Project follow ups",draftText);
        }
    }
}
