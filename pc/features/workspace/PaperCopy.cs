using System;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

// A single US Letter page. Only the rendered RGB JPEG goes into the PDF.
// No source strings, paths, links, fonts or document objects are interpolated.
static class PaperCopy {
    public const int Width=816,Height=1056,Scale=2;
    public static bool Accepts(string request){
        return Regex.IsMatch(request,@"\A(?:how would this fit on one page|fit (?:this|it) on one page|make this fit on one page)[.?!]?\z",
            RegexOptions.CultureInvariant|RegexOptions.IgnoreCase);
    }
    public static byte[] Document(byte[] frame){
        if(frame.Length<4 || frame[0]!=255 || frame[1]!=216 || frame[frame.Length-2]!=255 || frame.Last()!=217)
            throw new InvalidDataException();
        using(var stream=new MemoryStream()){
            Action<string> put=text=>{
                var bytes=Encoding.ASCII.GetBytes(text);
                stream.Write(bytes,0,bytes.Length);
            };
            var offsets=new long[5];
            Action<int> begin=id=>{
                offsets[id-1]=stream.Position;
                put(id.ToString(CultureInfo.InvariantCulture)+" 0 obj\n");
            };
            put("%PDF-1.4\n");
            begin(1);put("<< /Type /Catalog /Pages 2 0 R >>\nendobj\n");
            begin(2);put("<< /Type /Pages /Count 1 /Kids [3 0 R] >>\nendobj\n");
            begin(3);put("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /XObject << /page_image 4 0 R >> >> /Contents 5 0 R >>\nendobj\n");
            begin(4);put(String.Format(CultureInfo.InvariantCulture,
                "<< /Type /XObject /Subtype /Image /Width {0} /Height {1} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {2} >>\nstream\n",
                Width*Scale,Height*Scale,frame.Length));
            stream.Write(frame,0,frame.Length);put("\nendstream\nendobj\n");
            const string draw="q\n612 0 0 792 0 0 cm\n/page_image Do\nQ";
            begin(5);put("<< /Length "+draw.Length.ToString(CultureInfo.InvariantCulture)+" >>\nstream\n"+draw+"\nendstream\nendobj\n");
            long xref=stream.Position;
            put("xref\n0 6\n0000000000 65535 f \n");
            foreach(long offset in offsets)put(offset.ToString("D10",CultureInfo.InvariantCulture)+" 00000 n \n");
            put("trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"+xref.ToString(CultureInfo.InvariantCulture)+"\n%%EOF\n");
            return stream.ToArray();
        }
    }
    public static void Save(string path,byte[] frame){
        if(!String.Equals(Path.GetExtension(path),".pdf",StringComparison.OrdinalIgnoreCase) ||
           Path.GetFileName(path).Contains(":"))throw new IOException();
        var expected=Document(frame);
        using(var file=new FileStream(path,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){
            file.Write(expected,0,expected.Length);file.Flush(true);file.Position=0;
            using(var reader=new BinaryReader(file)){
                if(file.Length!=expected.Length || !reader.ReadBytes(expected.Length).SequenceEqual(expected))
                    throw new IOException();
            }
        }
    }
}
