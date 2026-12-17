using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Web.Script.Serialization;

// A plain, versioned data envelope. Never resolve types or accept arbitrary
// objects, paths, commands, scripts, new permissions or scheduling directives.
static class RecipeFormat {
    const string Header="Jump Master text recipe 1";
    static JavaScriptSerializer Codec(){return new JavaScriptSerializer{MaxJsonLength=32000,RecursionLimit=6};}
    public static string Export(Notebook.Lesson lesson){
        var steps=lesson.Steps.Select(s=>new[]{s.Before==null?"prepend":s.Before=="" && !s.WholeLine?"append":"replace",
            s.Before??"",s.After}).ToArray();
        var text=Codec().Serialize(new object[]{Header,lesson.Name,steps});
        Parse(text);
        return text;
    }
    static bool Clean(string text){
        return text!=null && !text.Any(c=>(Char.IsControl(c) && c!='\r' && c!='\n' && c!='\t') ||
            System.Globalization.CharUnicodeInfo.GetUnicodeCategory(c)==System.Globalization.UnicodeCategory.Format);
    }
    public static Notebook.Lesson Parse(string text){
        if(text.Length>32000)throw new FormatException();
        var envelope=Codec().DeserializeObject(text) as object[];
        if(envelope==null || envelope.Length!=3 || (envelope[0] as string)!=Header)throw new FormatException();
        var name=envelope[1] as string;
        var rows=envelope[2] as object[];
        if(!Clean(name) || name.Length>60 || name!=name.Trim() || name.Length==0 || name.Any(Char.IsControl) ||
            rows==null || rows.Length==0 || rows.Length>12)throw new FormatException();
        var lesson=new Notebook.Lesson{Name=name};
        foreach(var row in rows){
            var values=row as object[];
            if(values==null || values.Length!=3 || !values.All(v=>Clean(v as string)))throw new FormatException();
            string op=(string)values[0], from=(string)values[1], to=(string)values[2];
            if(op=="replace" && from!=to)lesson.Steps.Add(new Notebook.Step{Before=from,After=to,WholeLine=true});
            else if((op=="prepend" || op=="append") && from=="" && to!="")
                lesson.Steps.Add(new Notebook.Step{Before=op=="prepend"?null:"",After=to});
            else throw new FormatException();
        }
        return lesson;
    }
}
