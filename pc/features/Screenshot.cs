using System;
using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
using System.Threading.Tasks;

partial class Desktop {
    string captureTicket="";
    string captureResult="";
    // Match the entire request. Never turn "don't", a destination, or a
    // second step into permission to write an image.
    static bool ScreenshotWords(string text){
        return Regex.IsMatch((text??"").Trim(),@"\A(?:(?:can|could|would) you )?(?:please )?(?:(?:take|save|capture|grab) (?:a |the )?)?screen ?shot(?: (?:of (?:this|the screen)|please))?[.!?]?\z",
            RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    }
    void Init_Screenshot(){
        On("screenshot",ReceiveScreenshot);
        TaskEnded+=delegate{
            if(captureTicket!="" && !cancelled && !failed)CaptureIssue("No current frame was available. Check that the selected app is visible and try again.");
            captureTicket="";
            if(captureResult!=""){Add("Jump Master",captureResult);captureResult="";}
        };
    }
    void CaptureIssue(string why){
        captureTicket="";Add("Issue",why);UpdateFloat();
    }
    string StartScreenshot(){
        captureTicket=Guid.NewGuid().ToString("N");
        ScreenshotDeadline(captureTicket);
        return captureTicket;
    }
    async void ScreenshotDeadline(string id){
        await Task.Delay(10000);
        if(captureTicket!=id || closing)return;
        CaptureIssue("Screenshot timed out. Check the shared window and try again.");
        if(Busy)StopWorker();
    }
    static string SaveScreenshot(string pictures,byte[] jpeg){
        if(String.IsNullOrEmpty(pictures) || jpeg.Length<4 || jpeg[0]!=255 || jpeg[1]!=216 ||
           jpeg[jpeg.Length-2]!=255 || jpeg[jpeg.Length-1]!=217)
            throw new IOException("Missing pictures folder or invalid JPEG.");
        string folder=Path.Combine(pictures,"Jump Master");
        Directory.CreateDirectory(folder);
        string name="Screenshot "+DateTime.Now.ToString("yyyyMMdd-HHmmssfff")+"-"+Guid.NewGuid().ToString("N").Substring(0,6)+".jpg";
        string path=Path.Combine(folder,name);
        using(var stream=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
            stream.Write(jpeg,0,jpeg.Length);
        return name;
    }
    void ReceiveScreenshot(WorkerEvent e){
        object token,jpeg;
        if(captureTicket=="" || !e.Data.TryGetValue("id",out token) || token as string!=captureTicket ||
           cancelled || closing)return;
        captureTicket="";
        if(!e.Data.TryGetValue("jpeg",out jpeg) || !(jpeg is string)){
            CaptureIssue("Screenshot unavailable. "+e.Text);return;
        }
        try{
            var pictures=testing?Directory.GetCurrentDirectory():Environment.GetFolderPath(Environment.SpecialFolder.MyPictures);
            string name=SaveScreenshot(pictures,Convert.FromBase64String((string)jpeg));
            string result="Saved to Pictures\\Jump Master\\"+name;
            captureResult=result;
        }catch(Exception){CaptureIssue("Couldn't save the screenshot. Check write access and free space in your pictures folder.");}
    }
}
