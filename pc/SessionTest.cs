using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Speech.AudioFormat;
using System.Speech.Synthesis;
using System.Threading;
using System.Threading.Tasks;

partial class Desktop {
    // Only --check-session uses this input. Keep producing silence between
    // phrases so RecognizeMode.Multiple sees a continuous stream, not EOF.
    sealed class TestAudio : Stream {
        readonly Queue<byte> samples = new Queue<byte>();
        public readonly SpeechAudioFormatInfo Format = new SpeechAudioFormatInfo(
            16000, AudioBitsPerSample.Sixteen, AudioChannel.Mono);
        public int Reads;
        public void QueuePhrase(string text){
            using(var audio=new MemoryStream())
            using(var synth=new SpeechSynthesizer()){
                synth.SetOutputToAudioStream(audio,Format);
                synth.Speak(text);
                synth.SetOutputToNull();
                lock(samples){
                    foreach(var b in audio.ToArray())samples.Enqueue(b);
                    for(int i=0;i<32000;i++)samples.Enqueue(0);
                }
            }
        }
        public override int Read(byte[] buffer,int offset,int count){
            int n=(int)Math.Min(Math.Min(count,3200),Math.Max(0,Length-Position));
            Thread.Sleep(Math.Max(1,n/32));
            lock(samples){
                for(int i=0;i<n;i++)
                    buffer[offset+i]=samples.Count>0?samples.Dequeue():(byte)0;
            }
            Position+=n;
            Interlocked.Increment(ref Reads);
            return n;
        }
        public override bool CanRead{get{return true;}}
        public override bool CanSeek{get{return true;}}
        public override bool CanWrite{get{return false;}}
        public override void Flush(){}
        public override long Length{get{return 32000*90;}}
        public override long Position{get;set;}
        public override void SetLength(long size){throw new NotSupportedException();}
        public override long Seek(long pos,SeekOrigin origin){
            Position=(origin==SeekOrigin.Begin?0:origin==SeekOrigin.Current?Position:Length)+pos;
            return Position;
        }
        public override void Write(byte[] bytes,int offset,int count){throw new NotSupportedException();}
    }
    TestAudio testStream;
    async Task WaitForTurn(string expected){
        var watch=Stopwatch.StartNew();
        while(live && !failed && watch.ElapsedMilliseconds<12000){
            if(!Busy && finished && currentTask.Equals(expected,StringComparison.OrdinalIgnoreCase))return;
            await Task.Delay(75);
        }
        throw new Exception("Synthetic turn did not finish. Expected "+expected+", last task "+currentTask+
            ", live "+live+", reads "+testStream.Reads+". "+lastError);
    }
    async Task CheckContinuous(){
        if(!testing || !Demo)throw new InvalidOperationException();
        Compact();live=true;
        using(var first=new TestAudio())
        using(var second=new TestAudio()){
            try{
                testStream=first;
                OpenStream();UpdateFloat();
                first.QueuePhrase("Jump Master scroll up.");
                await WaitForTurn("scroll up");
                first.QueuePhrase("Jump Master scroll down.");
                await WaitForTurn("scroll down");
                ToggleMute();
                int reads=first.Reads;
                if(!muted || stream!=null)throw new Exception("Microphone still active");
                Prompt.Text="typed follow-up";await SubmitBar();
                if(first.Reads!=reads || !finished || currentTask!="typed follow-up")throw new Exception("Mute failed");
                testStream=second;ToggleMute();
                second.QueuePhrase("Jump Master scroll up.");
                await WaitForTurn("scroll up");
                Disconnect("");
                int last=second.Reads;
                await Task.Delay(500);
                if(live || stream!=null || last!=second.Reads)throw new Exception("Audio read after end");
            }finally{Disconnect("");testStream=null;}
        }
    }
}
