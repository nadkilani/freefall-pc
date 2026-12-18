using System;
using System.IO;

static partial class Program {
    static void CheckTime(){
        var q=new TimeQuestion("Find a time for New York and Berlin");
        q.Choose(new DateTime(2026,3,8));
        Expect(q.Count==92 && q.Range(q.Preferred(),q.Second).Contains("14:00"));
        q.Choose(new DateTime(2026,11,1));
        Expect(q.Count==100 && q.Range(4,q.First).Contains("-04:00") && q.Range(8,q.First).Contains("-05:00"));
        q.Choose(new DateTime(2026,7,15));
        int index=q.Preferred();
        Expect(q.Count==96 && q.Shared(index) && !q.Shared(index-1) && q.Range(index,q.Second).Contains("15:00"));
        string draft=q.Draft(index);
        Expect(draft.Contains("DTSTART:20260715T130000Z\r\nDTEND:20260715T133000Z") && !draft.Contains("ATTENDEE"));
        var path=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N")+".ics");
        q.Save(path,index);
        try{
            try{q.Save(path,index+1);Expect(false);}catch(IOException){}
            Expect(File.ReadAllText(path).Contains("DTSTART:20260715T130000Z"));
        }finally{File.Delete(path);}
        Expect(TimeQuestion.Accepts("Find a time that still works for Berlin."));
        try{new TimeQuestion("Find a time for Springfield");Expect(false);}catch(FormatException){}
        var far=new TimeQuestion("Find a time for London and Tokyo");
        far.Choose(new DateTime(2026,1,1));Expect(!far.Shared(far.Preferred()));
    }
}
