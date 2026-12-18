using System;
using System.IO;
using System.IO.Packaging;
using System.Linq;
using System.Security;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml;

// A self-contained snapshot. Only the approved labels, numeric values and
// totals enter the file. All strings are inline, never formulas or links.
static partial class BudgetWorkbook {
    const string Office="http://schemas.openxmlformats.org/officeDocument/2006/relationships/";
    const string Main="http://schemas.openxmlformats.org/spreadsheetml/2006/main";
    const string Content="application/vnd.openxmlformats-officedocument.spreadsheetml.";
    const string Book="<workbook xmlns='"+Main+"' xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships'>"+
        "<bookViews><workbookView/></bookViews><sheets><sheet name='Budget' sheetId='1' r:id='rId1'/></sheets></workbook>";
    const string Styles="<styleSheet xmlns='"+Main+"'>"+
        "<fonts count='2'><font><sz val='11'/><name val='Calibri'/></font><font><b/><sz val='11'/><color rgb='FFFFFFFF'/><name val='Calibri'/></font></fonts>"+
        "<fills count='3'><fill><patternFill patternType='none'/></fill><fill><patternFill patternType='gray125'/></fill>"+
        "<fill><patternFill patternType='solid'><fgColor rgb='FF166758'/><bgColor indexed='64'/></patternFill></fill></fills>"+
        "<borders count='1'><border/></borders><cellStyleXfs count='1'><xf numFmtId='0' fontId='0' fillId='0' borderId='0'/></cellStyleXfs>"+
        "<cellXfs count='4'><xf xfId='0'/><xf xfId='0' numFmtId='4' applyNumberFormat='1'/>"+
        "<xf xfId='0' fontId='1' fillId='2' applyFont='1' applyFill='1'/>"+
        "<xf xfId='0' fontId='1' fillId='2' applyFont='1' applyFill='1' numFmtId='4' applyNumberFormat='1'/></cellXfs>"+
        "<cellStyles count='1'><cellStyle name='Normal' xfId='0' builtinId='0'/></cellStyles></styleSheet>";

    static string Literal(string text){
        // Excel decodes literal _xNNNN_ escapes even in inline strings.
        return Regex.Replace(XmlConvert.VerifyXmlChars(text),@"_(?=[xX][0-9a-fA-F]{4}_)","_x005F_");
    }
    static string Label(string cell,string text,bool band){
        string safe=Literal(text);
        return "<c r='"+cell+"' s='"+(band?2:0)+"' t='inlineStr'><is><t xml:space='preserve'>"+
            SecurityElement.Escape(safe)+"</t></is></c>";
    }
    static string Number(string cell,decimal n,bool band){
        return "<c r='"+cell+"' s='"+(band?3:1)+"'><v>"+BudgetPlan.Number(n)+"</v></c>";
    }
    static string Sheet(BudgetPlan plan){
        int width=Math.Min(80,Math.Max(25,Enumerable.Range(0,plan.Count).Max(i=>plan.Label(i).Length)+6));
        var xml=new StringBuilder("<worksheet xmlns='"+Main+"'><sheetViews><sheetView workbookViewId='0'>"+
            "<pane ySplit='1' topLeftCell='A2' activePane='bottomLeft' state='frozen'/></sheetView></sheetViews>"+
            "<cols><col min='1' max='1' width='"+width+"' customWidth='1'/><col min='2' max='4' width='21' customWidth='1'/></cols>"+
            "<sheetData><row r='1'>"+Label("A1","Item",true)+Label("B1","Original",true)+
            Label("C1","Proposed",true)+Label("D1","Change",true)+"</row>");
        for(int i=0;i<=plan.Count;i++){
            bool total=i==plan.Count;
            decimal before=total?plan.Start:plan.Before(i),after=total?plan.Total:plan.Amount(i);
            int row=i+2;
            xml.Append("<row r='"+row+"'>").Append(Label("A"+row,total?"Total":plan.Label(i),total))
                .Append(Number("B"+row,before,total)).Append(Number("C"+row,after,total))
                .Append(Number("D"+row,after-before,total)).Append("</row>");
        }
        return xml.Append("</sheetData></worksheet>").ToString();
    }
    static Uri Part(Package file,string name,string type,string xml){
        var uri=new Uri("/xl/"+name+".xml",UriKind.Relative);
        var part=file.CreatePart(uri,Content+type+"+xml",CompressionOption.Normal);
        using(var w=new StreamWriter(part.GetStream(FileMode.Create,FileAccess.Write),new UTF8Encoding(false)))w.Write(xml);
        return uri;
    }
    public static void SaveNew(string path,BudgetPlan plan){
        if(!String.Equals(Path.GetExtension(path),".xlsx",StringComparison.OrdinalIgnoreCase) ||
           Path.GetFileName(path).Contains(":"))throw new IOException();
        string sheet=Sheet(plan);
        byte[] bytes;
        using(var memory=new MemoryStream()){
            using(var file=Package.Open(memory,FileMode.Create,FileAccess.ReadWrite)){
                var book=Part(file,"workbook","sheet.main",Book);
                file.CreateRelationship(book,TargetMode.Internal,Office+"officeDocument","rId1");
                var main=file.GetPart(book);
                var page=Part(file,"worksheets/sheet1","worksheet",sheet);
                var styles=Part(file,"styles","styles",Styles);
                main.CreateRelationship(PackUriHelper.GetRelativeUri(book,page),TargetMode.Internal,Office+"worksheet","rId1");
                main.CreateRelationship(PackUriHelper.GetRelativeUri(book,styles),TargetMode.Internal,Office+"styles","rId2");
            }
            bytes=memory.ToArray();
        }
        using(var file=new FileStream(path,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){
            file.Write(bytes,0,bytes.Length);file.Flush(true);file.Position=0;
            using(var input=new BinaryReader(file)){
                if(file.Length!=bytes.Length || !bytes.SequenceEqual(input.ReadBytes(bytes.Length)))throw new IOException();
            }
        }
    }
    static XmlDocument ReadXml(PackagePart part){
        var doc=new XmlDocument{XmlResolver=null};
        using(var stream=part.GetStream())
        using(var xml=XmlReader.Create(stream,new XmlReaderSettings{DtdProcessing=DtdProcessing.Prohibit,MaxCharactersInDocument=100000}))
            doc.Load(xml);
        return doc;
    }
    public static void Check(){
        var plan=new BudgetPlan("Fees & <tax>\t600\nTravel\t10.05\n_x0041_\t7");
        plan.Set(1,8.04m);
        string path=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N")+".xlsx");
        SaveNew(path,plan);
        try{
            plan.Reset();
            try{SaveNew(path,plan);throw new Exception("Overwrote a workbook");}catch(IOException){}
            using(var package=Package.Open(path,FileMode.Open,FileAccess.Read)){
                var book=package.GetPart(new Uri("/xl/workbook.xml",UriKind.Relative));
                var header=ReadXml(book);
                var part=package.GetPart(new Uri("/xl/worksheets/sheet1.xml",UriKind.Relative));
                var doc=ReadXml(part);
                if(header.GetElementsByTagName("workbookView",Main).Count!=1 ||
                   ((XmlElement)doc.GetElementsByTagName("sheetView",Main)[0]).GetAttribute("workbookViewId")!="0" ||
                   ((XmlElement)doc.GetElementsByTagName("pane",Main)[0]).GetAttribute("state")!="frozen")
                    throw new Exception("Missing frozen header");
                var cells=doc.GetElementsByTagName("c",Main);
                if(cells.Count!=20 || cells[4].InnerText!="Fees & <tax>" || cells[11].InnerText!="-2.01" ||
                   cells[12].InnerText!="_x005F_x0041_" || cells[18].InnerText!="615.04" ||
                   doc.GetElementsByTagName("f",Main).Count!=0)throw new Exception("Budget workbook did not match");
            }
        }finally{File.Delete(path);}
    }
}
