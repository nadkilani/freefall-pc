using System;
using System.IO;
using System.IO.Packaging;
using System.Linq;
using System.Text;
using System.Xml;
using System.Threading;

// Copy the approved table, never the original workbook or its features.
// Chart references are generated here and only point to this new worksheet.
static partial class BudgetWorkbook {
    const string ChartNs="http://schemas.openxmlformats.org/drawingml/2006/chart";
    const string DrawNs="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing";
    const string Rel="http://schemas.openxmlformats.org/officeDocument/2006/relationships";
    const string Drawing="<xdr:wsDr xmlns:xdr='"+DrawNs+"' xmlns:a='http://schemas.openxmlformats.org/drawingml/2006/main'>"+
        "<xdr:twoCellAnchor><xdr:from><xdr:col>4</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>0</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>"+
        "<xdr:to><xdr:col>14</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>16</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>"+
        "<xdr:graphicFrame macro=''><xdr:nvGraphicFramePr><xdr:cNvPr id='2' name='Comparison'/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>"+
        "<xdr:xfrm><a:off x='0' y='0'/><a:ext cx='0' cy='0'/></xdr:xfrm><a:graphic><a:graphicData uri='"+ChartNs+"'>"+
        "<c:chart xmlns:c='"+ChartNs+"' xmlns:r='"+Rel+"' r:id='rId1'/></a:graphicData></a:graphic></xdr:graphicFrame>"+
        "<xdr:clientData/></xdr:twoCellAnchor></xdr:wsDr>";
    static string Series(int index,string col,int last){
        return "<c:ser><c:idx val='"+index+"'/><c:order val='"+index+"'/><c:tx><c:strRef><c:f>Counts!$"+col+"$1</c:f></c:strRef></c:tx>"+
            "<c:cat><c:strRef><c:f>Counts!$A$2:$A$"+last+"</c:f></c:strRef></c:cat>"+
            "<c:val><c:numRef><c:f>Counts!$"+col+"$2:$"+col+"$"+last+"</c:f></c:numRef></c:val></c:ser>";
    }
    static string Chart(int last){
        return "<c:chartSpace xmlns:c='"+ChartNs+"'><c:chart><c:plotArea><c:lineChart><c:grouping val='standard'/>"+
            Series(0,"B",last)+Series(1,"C",last)+"<c:axId val='1'/><c:axId val='2'/></c:lineChart>"+
            "<c:catAx><c:axId val='1'/><c:scaling/><c:axPos val='b'/><c:crossAx val='2'/></c:catAx>"+
            "<c:valAx><c:axId val='2'/><c:scaling><c:min val='0'/></c:scaling><c:axPos val='l'/><c:majorGridlines/><c:crossAx val='1'/></c:valAx>"+
            "</c:plotArea><c:legend><c:legendPos val='b'/></c:legend></c:chart></c:chartSpace>";
    }
    static string CountSheet(CountTable data,string caption){
        var xml=new StringBuilder("<worksheet xmlns='"+Main+"' xmlns:r='"+Rel+"'><cols><col min='1' max='3' width='23' customWidth='1'/></cols>"+
            "<sheetData><row r='1'>"+Label("A1",data.Key,true)+Label("B1",data.Whole,true)+Label("C1",data.Part,true)+"</row>");
        int last=caption==null?data.Count+1:Math.Max(18,data.Count+1);
        for(int row=2;row<=last;row++){
            if(row>data.Count+1 && row!=18)continue;
            xml.Append("<row r='"+row+"'>");
            if(row<=data.Count+1){
                xml.Append(Label("A"+row,data.Name(row-2),false))
                    .Append("<c r='B"+row+"'><v>"+data.Total(row-2)+"</v></c>")
                    .Append("<c r='C"+row+"'><v>"+data.PartOf(row-2)+"</v></c>");
            }
            if(row==18 && caption!=null)xml.Append(Label("E18",caption,false).Replace("s='0'","s='4'"));
            xml.Append("</row>");
        }
        xml.Append("</sheetData>");
        if(caption!=null)xml.Append("<mergeCells count='1'><mergeCell ref='E18:N23'/></mergeCells>");
        return xml.Append("<drawing r:id='rId1'/></worksheet>").ToString();
    }
    static Uri Graphic(Package file,Uri owner,string name,string kind,string xml){
        var uri=new Uri("/xl/"+name+".xml",UriKind.Relative);
        var part=file.CreatePart(uri,"application/vnd.openxmlformats-officedocument.drawing"+(kind=="chart"?"ml.chart":"")+"+xml",CompressionOption.Normal);
        using(var w=new StreamWriter(part.GetStream(FileMode.Create,FileAccess.Write),new UTF8Encoding(false)))w.Write(xml);
        file.GetPart(owner).CreateRelationship(PackUriHelper.GetRelativeUri(owner,uri),TargetMode.Internal,Office+kind,"rId1");
        return uri;
    }
    public static byte[] CaptionBytes(CountTable data,string caption){
        var sheet=CountSheet(data,caption);
        using(var memory=new MemoryStream()){
            using(var file=Package.Open(memory,FileMode.Create,FileAccess.ReadWrite)){
                var book=Part(file,"workbook","sheet.main",Book.Replace("name='Budget'","name='Counts'"));
                file.CreateRelationship(book,TargetMode.Internal,Office+"officeDocument","rId1");
                var page=Part(file,"worksheets/sheet1","worksheet",sheet);
                var styles=Part(file,"styles","styles",Styles.Replace("cellXfs count='4'","cellXfs count='5'").Replace("</cellXfs>",
                    "<xf xfId='0' applyAlignment='1'><alignment vertical='top' wrapText='1'/></xf></cellXfs>"));
                file.GetPart(book).CreateRelationship(PackUriHelper.GetRelativeUri(book,page),TargetMode.Internal,Office+"worksheet","rId1");
                file.GetPart(book).CreateRelationship(PackUriHelper.GetRelativeUri(book,styles),TargetMode.Internal,Office+"styles","rId2");
                var drawing=Graphic(file,page,"drawings/drawing1","drawing",Drawing);
                Graphic(file,drawing,"charts/chart1","chart",Chart(data.Count+1));
            }
            byte[] output=memory.ToArray();
            using(var input=new MemoryStream(output))
            using(var file=Package.Open(input,FileMode.Open,FileAccess.Read)){
                var doc=ReadXml(file.GetPart(new Uri("/xl/worksheets/sheet1.xml",UriKind.Relative)));
                var cells=doc.GetElementsByTagName("c",Main).Cast<XmlElement>().ToDictionary(e=>e.GetAttribute("r"),e=>e.InnerText);
                if(cells.Count!=3*(data.Count+1)+(caption==null?0:1) || (caption!=null && cells["E18"]!=Literal(caption)))
                    throw new InvalidDataException();
                if(cells["A1"]!=Literal(data.Key) || cells["B1"]!=Literal(data.Whole) || cells["C1"]!=Literal(data.Part))
                    throw new InvalidDataException();
                for(int i=0;i<data.Count;i++){
                    string row=(i+2).ToString();
                    if(cells["A"+row]!=Literal(data.Name(i)) || cells["B"+row]!=data.Total(i).ToString() || cells["C"+row]!=data.PartOf(i).ToString())
                        throw new InvalidDataException();
                }
            }
            return output;
        }
    }
}

// Retain the checked bytes only while the preview is open. Stage a verified
// sibling before moving the original. Never overwrite a racing destination.
sealed class CaptionCopy {
    readonly byte[] withCaption,withoutCaption;
    readonly string path;
    public CaptionCopy(string destination,CountTable data,int index,int? baseline=null,bool brief=false){
        if(!String.Equals(Path.GetExtension(destination),".xlsx",StringComparison.OrdinalIgnoreCase) ||
           Path.GetFileName(destination).Contains(":"))throw new IOException();
        path=destination;
        withCaption=BudgetWorkbook.CaptionBytes(data,data.Caption(index,baseline,brief));
        withoutCaption=BudgetWorkbook.CaptionBytes(data,null);
    }
    static bool Matches(FileStream file,byte[] bytes){
        file.Position=0;
        return file.Length==bytes.Length && new BinaryReader(file).ReadBytes(bytes.Length).SequenceEqual(bytes);
    }
    static void Write(FileStream file,byte[] bytes){
        file.Position=0;file.Write(bytes,0,bytes.Length);file.SetLength(bytes.Length);file.Flush(true);
        if(!Matches(file,bytes))throw new IOException();
    }
    public void Save(CancellationToken token){
        token.ThrowIfCancellationRequested();
        using(var file=new FileStream(path,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None))Write(file,withCaption);
    }
    public string Recovery {get;private set;}
    public bool Undo(){return Undo(null);}
    bool Undo(Action beforeInstall){
        if(Recovery!=null)throw new IOException();
        if((File.GetAttributes(path) & (FileAttributes.ReadOnly|FileAttributes.ReparsePoint))!=0)return false;
        string folder=Path.GetDirectoryName(Path.GetFullPath(path));
        string stage=Path.Combine(folder,Path.GetRandomFileName()),backup=Path.Combine(folder,Path.GetRandomFileName());
        bool created=false;
        try{
            using(var original=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read|FileShare.Delete)){
                if(!Matches(original,withCaption))return false;
                using(var next=new FileStream(stage,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){
                    created=true;
                    Write(next,withoutCaption);
                }
                File.Move(path,backup);
                Recovery=backup;
            }
            using(var held=new FileStream(backup,FileMode.Open,FileAccess.Read,FileShare.Delete)){
                if(!Matches(held,withCaption) || (File.GetAttributes(backup) & FileAttributes.ReadOnly)!=0)return false;
                if(beforeInstall!=null)beforeInstall();
                using(var next=new FileStream(stage,FileMode.Open,FileAccess.Read,FileShare.Delete)){
                    if(!Matches(next,withoutCaption))throw new IOException();
                    File.Move(stage,path);created=false;
                }
                using(var check=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.None)){
                    if(!Matches(check,withoutCaption))throw new IOException();
                    File.Delete(backup);Recovery=null;
                }
            }
            return true;
        }finally{
            if(Recovery!=null && !File.Exists(path)){
                try{File.Move(backup,path);Recovery=null;}catch(IOException){}catch(UnauthorizedAccessException){}
            }
            if(created)try{File.Delete(stage);}catch(IOException){}catch(UnauthorizedAccessException){}
        }
    }
    public static void Check(){
        var data=new CountTable(VisitWeek.Sample());
        string path=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N")+".xlsx");
        var copy=new CaptionCopy(path,data,5);
        try{copy.Save(new CancellationToken(true));throw new Exception("Ignored stop");}catch(OperationCanceledException){}
        if(File.Exists(path))throw new Exception("Saved after stop");
        copy.Save(CancellationToken.None);
        try{
            try{copy.Save(CancellationToken.None);throw new Exception("Replaced an existing copy");}catch(IOException){}
            var attributes=File.GetAttributes(path);
            try{
                File.SetAttributes(path,attributes|FileAttributes.ReadOnly);
                if(copy.Undo())throw new Exception("Replaced a read-only workbook");
            }finally{File.SetAttributes(path,attributes);}
            try{copy.Undo(delegate{throw new IOException();});}catch(IOException){}
            if(copy.Recovery!=null || !File.ReadAllBytes(path).SequenceEqual(copy.withCaption))
                throw new Exception("Lost original after interrupted undo");
            if(!copy.Undo() || copy.Undo())throw new Exception("Undo did not check the copy");
            File.AppendAllText(path,"changed");
            if(copy.Undo())throw new Exception("Changed a stale copy");
        }finally{File.Delete(path);}
    }
}
