using System;
using System.Collections;
using System.Collections.Generic;
using System.Text.Json;

// The .NET Framework serializer the app uses, as far as pc/features/DeskBrowser.cs needs
// it, for the .NET 8 build of this check: objects as Dictionary<string,object>, arrays as
// ArrayList, whole numbers as int or long, other numbers as decimal or double.
namespace System.Web.Script.Serialization {
    class JavaScriptSerializer {
        public int MaxJsonLength, RecursionLimit;
        public string Serialize(object value){return JsonSerializer.Serialize(value);}
        public T Deserialize<T>(string text){
            try{
                using(var doc=JsonDocument.Parse(text))return (T)Read(doc.RootElement);
            }catch(JsonException e){throw new ArgumentException(e.Message);}
        }
        static object Read(JsonElement e){
            switch(e.ValueKind){
                case JsonValueKind.Object:
                    var d=new Dictionary<string,object>();
                    foreach(var p in e.EnumerateObject())d[p.Name]=Read(p.Value);
                    return d;
                case JsonValueKind.Array:
                    var a=new ArrayList();
                    foreach(var v in e.EnumerateArray())a.Add(Read(v));
                    return a;
                case JsonValueKind.String: return e.GetString();
                case JsonValueKind.True: return true;
                case JsonValueKind.False: return false;
                case JsonValueKind.Number:
                    int i;long l;decimal m;
                    if(e.TryGetInt32(out i))return i;
                    if(e.TryGetInt64(out l))return l;
                    if(e.TryGetDecimal(out m))return m;
                    return e.GetDouble();
                default: return null;
            }
        }
    }
}
