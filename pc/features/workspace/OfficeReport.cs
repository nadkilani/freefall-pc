using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Packaging;
using System.Linq;
using System.Security;
using System.Text;
using System.Threading;
using System.Xml;

// All output is editable Office text and geometry. No external relationships,
// macros, formulas, remote templates or dependence on an Office installation.
static class OfficeReport {
    const string Office="http://schemas.openxmlformats.org/officeDocument/2006/relationships/";
    const string Content="application/vnd.openxmlformats-officedocument.";
    const string Ppt=Content+"presentationml.";
    const string Ns=" xmlns:a='http://schemas.openxmlformats.org/drawingml/2006/main' xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships' xmlns:p='http://schemas.openxmlformats.org/presentationml/2006/main'";
    const string Groups="<p:nvGrpSpPr><p:cNvPr id='1' name=''/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x='0' y='0'/><a:ext cx='0' cy='0'/><a:chOff x='0' y='0'/><a:chExt cx='0' cy='0'/></a:xfrm></p:grpSpPr>";
    const string Colors="<p:clrMap bg1='lt1' tx1='dk1' bg2='lt2' tx2='dk2' accent1='accent1' accent2='accent2' accent3='accent3' accent4='accent4' accent5='accent5' accent6='accent6' hlink='hlink' folHlink='folHlink'/>";
    static string E(string text){
        var clean=new StringBuilder(text.Length);
        for(int i=0;i<text.Length;i++){
            if(XmlConvert.IsXmlChar(text[i]))clean.Append(text[i]);
            else if(Char.IsSurrogatePair(text,i)){clean.Append(text,i,2);i++;}
        }
        return SecurityElement.Escape(clean.ToString());
    }
    static PackagePart Write(Package zip,string path,string type,string xml){
        var part=zip.CreatePart(new Uri("/"+path,UriKind.Relative),type,CompressionOption.Normal);
        using(var w=new StreamWriter(part.GetStream(FileMode.Create,FileAccess.Write),new UTF8Encoding(false)))w.Write(xml);
        return part;
    }
    static void Link(PackagePart source,PackagePart target,string kind,string id){
        source.CreateRelationship(PackUriHelper.GetRelativeUri(source.Uri,target.Uri),TargetMode.Internal,Office+kind,id);
    }
    static void Root(Package zip,PackagePart main){
        zip.CreateRelationship(main.Uri,TargetMode.Internal,Office+"officeDocument","rId1");
    }
    public static string Export(ProjectBrief brief,string folder,CancellationToken stop){
        string path=Path.Combine(folder,"Briefing "+Guid.NewGuid().ToString("N").Substring(0,10));
        stop.ThrowIfCancellationRequested();Directory.CreateDirectory(path);
        using(var package=Package.Open(Path.Combine(path,"Briefing.docx"),FileMode.CreateNew,FileAccess.ReadWrite))
            Word(package,brief);
        stop.ThrowIfCancellationRequested();
        using(var package=Package.Open(Path.Combine(path,"Briefing.pptx"),FileMode.CreateNew,FileAccess.ReadWrite))
            Deck(package,brief,stop);
        return path;
    }
    static string Paragraph(string text,int size,string ink,bool bold,bool keep){
        return "<w:p><w:pPr>"+(keep?"<w:keepNext/>":"")+"<w:spacing w:before='80' w:after='100'/></w:pPr><w:r><w:rPr><w:rFonts w:ascii='Segoe UI' w:hAnsi='Segoe UI'/>"+
            (bold?"<w:b/>":"")+"<w:color w:val='"+ink+"'/><w:sz w:val='"+size+"'/></w:rPr><w:t xml:space='preserve'>"+
            E(text).Replace("\r\n","\n").Replace('\r','\n').Replace("\n","</w:t><w:br/><w:t xml:space='preserve'>")+"</w:t></w:r></w:p>";
    }
    static void Word(Package zip,ProjectBrief brief){
        var body=new StringBuilder("<w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'><w:body>");
        body.Append(Paragraph("PROJECT BRIEF     /     "+brief.Snapshot,20,"186657",true,true));
        body.Append(Paragraph(brief.Title,56,"112A3C",true,true));
        body.Append(Paragraph("Review draft   ·   "+brief.Items.Count+" items   ·   "+brief.Items.Select(c=>c.Source).Distinct().Count()+" source locations",21,"576A78",false,false));
        foreach(var g in brief.Items.GroupBy(c=>c.Topic)){
            body.Append(Paragraph(g.Key,33,"166758",true,true));
            foreach(var card in g){
                body.Append(Paragraph(card.Text,24,"172E40",false,true));
                body.Append(Paragraph(card.Source,19,"546879",false,false));
            }
        }
        body.Append("<w:sectPr><w:pgSz w:w='12240' w:h='15840'/><w:pgMar w:top='1150' w:right='1200' w:bottom='1150' w:left='1200' w:header='560' w:footer='560' w:gutter='0'/></w:sectPr></w:body></w:document>");
        Root(zip,Write(zip,"word/document.xml",Content+"wordprocessingml.document.main+xml",body.ToString()));
    }

    static string ThemeXml(){
        var names=new[]{"dk1","lt1","dk2","lt2","accent1","accent2","accent3","accent4","accent5","accent6","hlink","folHlink"};
        var colors=new[]{"112A3C","FFFFFF","19364C","F3F6F8","009580","F7854D","F2CE83","6799B6","C27E8E","68759B","006EAB","714A95"};
        string fill="<a:solidFill><a:schemeClr val='phClr'/></a:solidFill>";
        string fonts="<a:latin typeface='Segoe UI'/><a:ea typeface=''/><a:cs typeface=''/>";
        return "<a:theme"+Ns+" name='Field notes'><a:themeElements><a:clrScheme name='Ocean'>"+
            String.Concat(names.Select((n,i)=>"<a:"+n+"><a:srgbClr val='"+colors[i]+"'/></a:"+n+">"))+
            "</a:clrScheme><a:fontScheme name='Segoe'><a:majorFont>"+fonts+"</a:majorFont><a:minorFont>"+fonts+
            "</a:minorFont></a:fontScheme><a:fmtScheme name='Plain'><a:fillStyleLst>"+fill+fill+fill+"</a:fillStyleLst><a:lnStyleLst>"+
            String.Concat(Enumerable.Repeat("<a:ln w='9525'>"+fill+"</a:ln>",3))+"</a:lnStyleLst><a:effectStyleLst>"+
            String.Concat(Enumerable.Repeat("<a:effectStyle><a:effectLst/></a:effectStyle>",3))+"</a:effectStyleLst><a:bgFillStyleLst>"+
            fill+fill+fill+"</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>";
    }
    static string Text(int id,string words,int x,int y,int width,int height,int size,string ink,bool bold){
        return "<p:sp><p:nvSpPr><p:cNvPr id='"+id+"' name='Text "+id+"'/><p:cNvSpPr txBox='1'/><p:nvPr/></p:nvSpPr>"+
            "<p:spPr><a:xfrm><a:off x='"+x*9525+"' y='"+y*9525+"'/><a:ext cx='"+width*9525+"' cy='"+height*9525+"'/></a:xfrm>"+
            "<a:prstGeom prst='rect'><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody><a:bodyPr lIns='0' tIns='0' rIns='0' bIns='0' wrap='square'>"+
            "<a:normAutofit/></a:bodyPr><a:lstStyle/><a:p><a:r><a:rPr lang='en-US' sz='"+size*100+"' b='"+(bold?"1":"0")+"'>"+
            "<a:solidFill><a:srgbClr val='"+ink+"'/></a:solidFill><a:latin typeface='Segoe UI'/></a:rPr><a:t>"+E(words)+"</a:t></a:r></a:p></p:txBody></p:sp>";
    }
    static string Page(string color,string shapes){
        return "<p:sld"+Ns+"><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val='"+color+"'/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>"+
            Groups+shapes+"</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>";
    }
    static void Deck(Package zip,ProjectBrief brief,CancellationToken stop){
        var theme=Write(zip,"ppt/theme/theme1.xml",Content+"theme+xml",ThemeXml());
        var master=Write(zip,"ppt/slideMasters/slideMaster1.xml",Ppt+"slideMaster+xml",
            "<p:sldMaster"+Ns+"><p:cSld><p:spTree>"+Groups+"</p:spTree></p:cSld>"+Colors+
            "<p:sldLayoutIdLst><p:sldLayoutId id='2147483649' r:id='rId1'/></p:sldLayoutIdLst></p:sldMaster>");
        var layout=Write(zip,"ppt/slideLayouts/slideLayout1.xml",Ppt+"slideLayout+xml",
            "<p:sldLayout"+Ns+" type='blank' preserve='1'><p:cSld name='Blank'><p:spTree>"+Groups+"</p:spTree></p:cSld></p:sldLayout>");
        Link(master,layout,"slideLayout","rId1");Link(master,theme,"theme","rId2");Link(layout,master,"slideMaster","rId1");
        var slides=new List<string>();
        slides.Add(Page("102B3E",Text(2,"PROJECT BRIEF     /     "+brief.Snapshot,78,64,1130,53,17,"83E0C7",true)+
            Text(3,ProjectBrief.Short(brief.Title,68),75,187,1120,252,49,"FFFFFF",true)+
            Text(4,brief.Items.Count+" items    /    "+brief.Items.Select(c=>c.Source).Distinct().Count()+" source locations",80,494,1090,70,26,"EAF2F5",false)+
            Text(5,"JUMP MASTER     +     REVIEW DRAFT",80,626,1110,41,15,"F6A173",true)));
        foreach(var g in brief.Items.GroupBy(c=>c.Topic)){
            var list=g.ToList();
            for(int k=0;k<list.Count;k+=2){
                string text=Text(2,"PROJECT BRIEF     /     "+slides.Count.ToString("00"),72,48,990,44,16,"166758",true)+
                    Text(3,g.Key,70,105,1120,92,40,"112A3C",true);
                int j=0;
                foreach(var card in list.Skip(k).Take(2)){
                    int y=213+j*207,id=4+j*3;
                    text+=Text(id,(1+k+j).ToString("00"),73,y,75,60,24,"187765",true)+
                        Text(id+1,ProjectBrief.Short(card.Text,177),158,y,1018,145,21,"112A3C",false)+
                        Text(id+2,ProjectBrief.Short(card.Source,94),158,y+145,1020,43,14,"596E7B",true);
                    j++;
                }
                text+=Text(10,"Review draft    /    See the Word brief for full excerpts and locations.",72,663,1150,32,13,"596E7B",false);
                slides.Add(Page("F6F8FA",text));
            }
        }
        var presentation=Write(zip,"ppt/presentation.xml",Ppt+"presentation.main+xml",
            "<p:presentation"+Ns+"><p:sldMasterIdLst><p:sldMasterId id='2147483648' r:id='rId1'/></p:sldMasterIdLst><p:sldIdLst>"+
            String.Concat(slides.Select((s,i)=>"<p:sldId id='"+(256+i)+"' r:id='rId"+(i+2)+"'/>"))+
            "</p:sldIdLst><p:sldSz cx='12192000' cy='6858000'/><p:notesSz cx='6858000' cy='9144000'/></p:presentation>");
        Root(zip,presentation);Link(presentation,master,"slideMaster","rId1");
        for(int i=0;i<slides.Count;i++){
            stop.ThrowIfCancellationRequested();
            var part=Write(zip,"ppt/slides/slide"+(i+1)+".xml",Ppt+"slide+xml",slides[i]);
            Link(presentation,part,"slide","rId"+(i+2));Link(part,layout,"slideLayout","rId1");
        }
    }
}
