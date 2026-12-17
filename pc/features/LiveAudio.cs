using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

// Live voice: the microphone and the speaker for a Live session (Live.cs).
//
// Audio on the wire is PCM16 little endian, 24 kHz, mono, in chunks of about
// 40 ms (UI to worker op `audio`, worker to UI kind `voice`). Windows opens
// that format directly in shared mode and resamples for the device.
//
// The devices sit behind two small interfaces so the self-test runs on a
// machine with no audio devices: a WAV file stands in for the microphone and
// a null sink for the speaker. The real ones use winmm (waveIn, waveOut) by
// P/Invoke: no NuGet, nothing installed.
//
// Everything above the winmm classes is plain arithmetic with no Windows
// call, so pc/check/live builds it for .NET 8 and checks it on any OS.
interface ILiveMicrophone : IDisposable {
    // Start capturing; `chunk` gets about 40 ms of PCM16 24 kHz mono at a time
    // on a capture thread, `failed` a plain sentence when the device stops.
    void Start(Action<byte[]> chunk,Action<string> failed);
    void Stop();
    bool Open {get;}
}
interface ILiveSpeaker : IDisposable {
    // Queue PCM16 24 kHz mono to play after what is already queued.
    void Play(byte[] pcm);
    // Drop everything queued at once (the person talked over the reply).
    void Drop();
}

static class LivePcm {
    public const int Rate=24000, BytesPerSecond=Rate*2;
    public const int ChunkMs=40, ChunkBytes=BytesPerSecond*ChunkMs/1000;   // 1920
    // The longest chunk the worker takes in one `audio` line.
    public const int MaxChunkBytes=BytesPerSecond*200/1000;

    public static double Milliseconds(int bytes){return bytes*1000.0/BytesPerSecond;}

    // A WAV file (PCM, 8 or 16 bit, any rate, any channels) as PCM16 24 kHz mono.
    // Null when it is not a PCM WAV this reads.
    public static byte[] FromWav(byte[] file){
        if(file==null || file.Length<12 || Tag(file,0)!="RIFF" || Tag(file,8)!="WAVE")return null;
        int format=0, channels=0, rate=0, bits=0, at=12;
        byte[] data=null;
        while(at+8<=file.Length){
            string id=Tag(file,at);
            int size=BitConverter.ToInt32(file,at+4);
            int body=at+8;
            if(size<0 || body+size>file.Length)size=file.Length-body;
            if(id=="fmt " && size>=16){
                format=BitConverter.ToUInt16(file,body);channels=BitConverter.ToUInt16(file,body+2);
                rate=BitConverter.ToInt32(file,body+4);bits=BitConverter.ToUInt16(file,body+14);
                // WAVE_FORMAT_EXTENSIBLE: the sub format's first two bytes name PCM.
                if(format==0xFFFE && size>=26)format=BitConverter.ToUInt16(file,body+24);
            }else if(id=="data"){
                data=new byte[size];Buffer.BlockCopy(file,body,data,0,size);
            }
            at=body+size+(size&1);
        }
        if(data==null || format!=1 || channels<1 || rate<1000 || (bits!=16 && bits!=8))return null;
        int frame=channels*bits/8, frames=data.Length/frame;
        var mono=new double[frames];
        for(int i=0;i<frames;i++){
            double sum=0;
            for(int c=0;c<channels;c++){
                int o=i*frame+c*bits/8;
                sum+=bits==16?BitConverter.ToInt16(data,o):(data[o]-128)*256;
            }
            mono[i]=sum/channels;
        }
        return ToPcm16(Resample(mono,rate,Rate));
    }
    static string Tag(byte[] b,int at){return at+4>b.Length?"":System.Text.Encoding.ASCII.GetString(b,at,4);}

    // Linear resampling: enough for speech going to a realtime model.
    public static double[] Resample(double[] samples,int from,int to){
        if(from==to || samples.Length==0)return samples;
        int n=(int)((long)samples.Length*to/from);
        var output=new double[n];
        for(int i=0;i<n;i++){
            double pos=(double)i*from/to;
            int a=(int)pos;double t=pos-a;
            double x=samples[Math.Min(a,samples.Length-1)], y=samples[Math.Min(a+1,samples.Length-1)];
            output[i]=x+(y-x)*t;
        }
        return output;
    }
    public static byte[] ToPcm16(double[] samples){
        var b=new byte[samples.Length*2];
        for(int i=0;i<samples.Length;i++){
            int v=(int)Math.Round(samples[i]);
            v=Math.Max(-32768,Math.Min(32767,v));
            b[2*i]=(byte)(v&0xFF);b[2*i+1]=(byte)((v>>8)&0xFF);
        }
        return b;
    }
}

// Splits a stream of PCM bytes into whole chunks of one size; the rest waits
// for more. Flush gives the rest (an even number of bytes) at the end.
sealed class PcmChunker {
    readonly int size;
    readonly MemoryStream pending=new MemoryStream();
    public PcmChunker(int bytes){size=Math.Max(2,bytes&~1);}
    public List<byte[]> Add(byte[] pcm,int count){
        var output=new List<byte[]>();
        pending.Write(pcm,0,count);
        if(pending.Length<size)return output;
        var all=pending.ToArray();
        int at=0;
        for(;at+size<=all.Length;at+=size){var c=new byte[size];Buffer.BlockCopy(all,at,c,0,size);output.Add(c);}
        pending.SetLength(0);pending.Write(all,at,all.Length-at);
        return output;
    }
    public byte[] Flush(){
        var rest=pending.ToArray();pending.SetLength(0);
        int even=rest.Length&~1;
        if(even==0)return null;
        if(even==rest.Length)return rest;
        var c=new byte[even];Buffer.BlockCopy(rest,0,c,0,even);return c;
    }
}

// Microphone audio heard before the worker takes it (Live.cs holds it from the
// click until the worker says worker_ready): kept in order, the newest
// `Seconds` only, and given back joined into lines of at most `max` bytes.
// The worker keeps what comes after that the same way until the session is up.
sealed class EarlyAudio {
    public const int Seconds=15;
    readonly Queue<byte[]> parts=new Queue<byte[]>();
    readonly int limit;
    public int Bytes {get; private set;}       // kept now
    public long Dropped {get; private set;}    // let go from the oldest end
    public long Kept {get; private set;}       // ever kept
    public EarlyAudio(int seconds){limit=LivePcm.BytesPerSecond*Math.Max(1,seconds);}
    public EarlyAudio():this(Seconds){}
    public int Limit{get{return limit;}}
    public void Add(byte[] pcm){
        if(pcm==null || pcm.Length==0)return;
        parts.Enqueue(pcm);Bytes+=pcm.Length;Kept+=pcm.Length;
        while(Bytes>limit){var old=parts.Dequeue();Bytes-=old.Length;Dropped+=old.Length;}
    }
    // Everything kept, oldest first, in lines of at most `max` bytes (an even
    // number). Empties the buffer.
    public List<byte[]> Drain(int max){
        max=Math.Max(2,max&~1);
        var output=new List<byte[]>();
        var now=new MemoryStream();
        while(parts.Count>0){
            var part=parts.Dequeue();
            if(now.Length>0 && now.Length+part.Length>max){output.Add(now.ToArray());now.SetLength(0);}
            int at=0;
            while(part.Length-at+now.Length>max){
                int take=max-(int)now.Length;
                now.Write(part,at,take);at+=take;
                output.Add(now.ToArray());now.SetLength(0);
            }
            now.Write(part,at,part.Length-at);
        }
        if(now.Length>0)output.Add(now.ToArray());
        Bytes=0;
        return output;
    }
    public void Clear(){parts.Clear();Bytes=0;}
}

// What the speaker has queued, by the clock: the voice plays until `Until`.
// The echo rule asks it whether the reply is still playing (plus a short tail
// for the room), and an interrupt sets it back to now. `Began` is when the
// reply that plays now started: a reply starts when voice comes after the
// last one and its tail are over.
sealed class VoiceClock {
    public const double TailMs=BargeIn.TailMs;
    double until;
    public int Queued {get; private set;}       // chunks queued since the last drop
    public long Dropped {get; private set;}     // chunks dropped by interrupts
    public double Began {get; private set;}     // ms; -1 before the first reply
    public VoiceClock(){Began=-1;}
    public double Until{get{return until;}}
    public void Add(int bytes,double nowMs){
        if(!Playing(nowMs))Began=nowMs;
        until=Math.Max(until,nowMs)+LivePcm.Milliseconds(bytes);
        Queued++;
    }
    public void Drop(double nowMs){
        if(until>nowMs)Dropped+=Queued;
        until=nowMs;Queued=0;
    }
    // Still playing, or within the tail after it.
    public bool Playing(double nowMs){return Began>=0 && nowMs<until+TailMs;}
}

// The speaker side of a Live session: the device and its clock. One per session.
sealed class LiveVoice : IDisposable {
    readonly ILiveSpeaker speaker;
    readonly Func<double> now;
    public readonly VoiceClock Clock=new VoiceClock();
    double hushUntil=-1;
    public long Played {get; private set;}
    public int Hushed {get; private set;}      // chunks dropped after a barge-in (they were on the way)
    public LiveVoice(ILiveSpeaker speaker,Func<double> now){this.speaker=speaker;this.now=now;}
    public void Play(byte[] pcm){
        if(pcm==null || pcm.Length<2)return;
        double t=now();
        if(t<hushUntil){Hushed++;return;}
        Clock.Add(pcm.Length,t);Played+=pcm.Length;
        speaker.Play(pcm);
    }
    // `live_activity interrupted`: what is queued goes at once, and voice plays again.
    public void Interrupt(){speaker.Drop();Clock.Drop(now());hushUntil=-1;}
    // The person talked over the reply (BargeIn): it stops at once, and the
    // voice still on its way is dropped until the model says it was
    // interrupted, or for BargeIn.InFlightMs.
    public void Cut(){Interrupt();hushUntil=now()+BargeIn.InFlightMs;}
    public bool Playing{get{return Clock.Playing(now());}}
    public void Dispose(){try{speaker.Drop();}finally{speaker.Dispose();}}
}

// Barge-in on speakers (Headphones off). While the reply plays the microphone
// hears it, so what it hears is held back, not sent. It is kept in a small
// ring, and the first LearnMs of each reply give the level of that echo (a
// running estimate over the session). When the microphone then stays above
// Ratio times the echo, and above FloorRms, for SustainMs, the person is
// talking over the reply: the reply stops (LiveVoice.Cut), the last KeepMs
// that were held back go out in order, and everything after goes out too
// until the next reply. Pure arithmetic: pc/check/live checks it on any OS.
sealed class BargeIn {
    // The numbers need tuning on real hardware (laptop speakers and microphone,
    // a desk microphone, a webcam): count barge-ins in a real session (`Count`,
    // reported in the Live usage line) before changing them.
    public const double LearnMs=300;      // the start of each reply: its level is the echo
    public const double Ratio=2.5;        // speech is this many times the echo level
    public const double FloorRms=600;     // and at least this level (PCM16 RMS, about -35 dBFS)
    public const double SustainMs=150;    // without a break for this long
    public const double KeepMs=500;       // what was held back that is sent on a barge-in
    public const double InFlightMs=1500;  // after a barge-in, voice still arriving is dropped this long at most
    public const double TailMs=250;       // after the reply ends the room still echoes this long
    public const double EchoWeight=0.3;   // how far each reply moves the running echo estimate

    readonly Queue<byte[]> held=new Queue<byte[]>();
    int heldBytes;
    double reply=-2, learnSum, learnedMs, aboveMs;
    bool open;
    public double Echo {get; private set;}  // the running echo level; -1 before the first reply was measured
    public int Count {get; private set;}    // barge-ins this session
    public bool Fired {get; private set;}   // the last Hear was a barge-in
    public BargeIn(){Echo=-1;}

    public static double Rms(byte[] pcm){
        int n=pcm==null?0:pcm.Length/2;
        if(n==0)return 0;
        double sum=0;
        for(int i=0;i<n;i++){double v=(short)(pcm[2*i]|(pcm[2*i+1]<<8));sum+=v*v;}
        return Math.Sqrt(sum/n);
    }
    // The level the microphone must stay above to count as the person speaking.
    public double Threshold{get{return Math.Max(FloorRms,Echo<0?0:Echo*Ratio);}}
    public int HeldBytes{get{return heldBytes;}}

    // One microphone chunk. `playing`: the reply plays (or is in its tail);
    // `began`: when that reply started (VoiceClock.Began). Returns what to send
    // now, oldest first: the chunk when no reply plays, nothing while it is
    // held back, the held audio and the chunk on a barge-in.
    public List<byte[]> Hear(byte[] pcm,bool playing,double began){
        Fired=false;
        var send=new List<byte[]>();
        if(pcm==null || pcm.Length<2)return send;
        if(!playing){Forget();send.Add(pcm);return send;}
        if(began!=reply){Forget();reply=began;learnSum=learnedMs=0;}
        if(open){send.Add(pcm);return send;}
        double ms=LivePcm.Milliseconds(pcm.Length), rms=Rms(pcm);
        Keep(pcm);
        if(learnedMs<LearnMs){
            learnSum+=rms*ms;learnedMs+=ms;
            if(learnedMs>=LearnMs){
                double level=learnSum/learnedMs;
                Echo=Echo<0?level:Echo*(1-EchoWeight)+level*EchoWeight;
            }
            return send;
        }
        aboveMs=rms>Threshold?aboveMs+ms:0;
        if(aboveMs<SustainMs)return send;
        open=true;Fired=true;Count++;
        send.AddRange(held);
        held.Clear();heldBytes=0;aboveMs=0;
        return send;
    }
    void Keep(byte[] pcm){
        held.Enqueue(pcm);heldBytes+=pcm.Length;
        int limit=(int)(LivePcm.BytesPerSecond*KeepMs/1000);
        while(heldBytes>limit && held.Count>1){heldBytes-=held.Dequeue().Length;}
    }
    void Forget(){held.Clear();heldBytes=0;aboveMs=0;open=false;}
}

// ---- stand-ins for machines with no audio devices (the self-test, CI)

// Counts what it was given; plays nothing.
sealed class NullSpeaker : ILiveSpeaker {
    public long Bytes, Drops;
    public int Chunks;
    public void Play(byte[] pcm){Bytes+=pcm.Length;Chunks++;}
    public void Drop(){Drops++;}
    public void Dispose(){}
}

// A WAV file as the microphone: its audio in 40 ms chunks, every 40 ms on a
// thread (realtime) or all at once on Start (for a test that wants it now).
sealed class WavMicrophone : ILiveMicrophone {
    readonly byte[] pcm;
    readonly bool realtime;
    volatile bool open;
    Thread thread;
    public WavMicrophone(byte[] pcm24k,bool realtime){pcm=pcm24k??new byte[0];this.realtime=realtime;}
    public static WavMicrophone FromFile(string path,bool realtime){
        var pcm=LivePcm.FromWav(File.ReadAllBytes(path));
        if(pcm==null)throw new InvalidDataException("Not a PCM WAV file: "+Path.GetFileName(path));
        return new WavMicrophone(pcm,realtime);
    }
    public bool Open{get{return open;}}
    public void Start(Action<byte[]> chunk,Action<string> failed){
        if(open)return;
        open=true;
        Action pump=delegate{
            var chunker=new PcmChunker(LivePcm.ChunkBytes);
            foreach(var c in chunker.Add(pcm,pcm.Length)){
                if(!open)return;
                chunk(c);
                if(realtime)Thread.Sleep(LivePcm.ChunkMs);
            }
            var rest=chunker.Flush();
            if(open && rest!=null)chunk(rest);
        };
        if(!realtime){pump();return;}
        thread=new Thread(delegate(){pump();}){IsBackground=true,Name="Live WAV source"};
        thread.Start();
    }
    public void Stop(){open=false;var t=thread;thread=null;if(t!=null && t!=Thread.CurrentThread)t.Join(500);}
    public void Dispose(){Stop();}
}

// ---- winmm: the real microphone and speaker (Windows only; never run on CI)

static class WinMM {
    [StructLayout(LayoutKind.Sequential,Pack=2)]
    public struct WaveFormat {
        public ushort Tag, Channels; public uint Rate, BytesPerSecond; public ushort Align, Bits, Extra;
        public static WaveFormat Live(){
            return new WaveFormat{Tag=1,Channels=1,Rate=LivePcm.Rate,BytesPerSecond=LivePcm.BytesPerSecond,Align=2,Bits=16,Extra=0};
        }
    }
    [StructLayout(LayoutKind.Sequential)]
    public struct WaveHeader {
        public IntPtr Data; public uint Length, Recorded; public IntPtr User; public uint Flags, Loops; public IntPtr Next, Reserved;
    }
    public const uint WaveMapper=0xFFFFFFFF;
    public const int CallbackNull=0, CallbackEvent=0x50000;
    public const uint Done=1;
    public static readonly int HeaderSize=Marshal.SizeOf(typeof(WaveHeader));

    [DllImport("winmm.dll")] public static extern int waveInOpen(out IntPtr h,uint device,ref WaveFormat format,IntPtr callback,IntPtr instance,int flags);
    [DllImport("winmm.dll")] public static extern int waveInPrepareHeader(IntPtr h,IntPtr header,int size);
    [DllImport("winmm.dll")] public static extern int waveInUnprepareHeader(IntPtr h,IntPtr header,int size);
    [DllImport("winmm.dll")] public static extern int waveInAddBuffer(IntPtr h,IntPtr header,int size);
    [DllImport("winmm.dll")] public static extern int waveInStart(IntPtr h);
    [DllImport("winmm.dll")] public static extern int waveInReset(IntPtr h);
    [DllImport("winmm.dll")] public static extern int waveInClose(IntPtr h);
    [DllImport("winmm.dll")] public static extern int waveOutOpen(out IntPtr h,uint device,ref WaveFormat format,IntPtr callback,IntPtr instance,int flags);
    [DllImport("winmm.dll")] public static extern int waveOutPrepareHeader(IntPtr h,IntPtr header,int size);
    [DllImport("winmm.dll")] public static extern int waveOutUnprepareHeader(IntPtr h,IntPtr header,int size);
    [DllImport("winmm.dll")] public static extern int waveOutWrite(IntPtr h,IntPtr header,int size);
    [DllImport("winmm.dll")] public static extern int waveOutReset(IntPtr h);
    [DllImport("winmm.dll")] public static extern int waveOutClose(IntPtr h);

    // One header and its data in unmanaged memory, so neither moves while Windows holds it.
    public static IntPtr NewHeader(int bytes){
        IntPtr header=Marshal.AllocHGlobal(HeaderSize);
        var h=new WaveHeader{Data=Marshal.AllocHGlobal(bytes),Length=(uint)bytes};
        Marshal.StructureToPtr(h,header,false);
        return header;
    }
    public static WaveHeader Read(IntPtr header){return (WaveHeader)Marshal.PtrToStructure(header,typeof(WaveHeader));}
    public static void Free(IntPtr header){
        if(header==IntPtr.Zero)return;
        var h=Read(header);
        if(h.Data!=IntPtr.Zero)Marshal.FreeHGlobal(h.Data);
        Marshal.FreeHGlobal(header);
    }
    public static void Check(int result,string what){
        if(result!=0)throw new IOException(what+" (Windows audio error "+result+").");
    }
}

// The default microphone through waveIn: four 40 ms buffers, refilled from one
// thread woken by the driver's event. Nothing is written to disk.
sealed class WaveInMicrophone : ILiveMicrophone {
    const int Buffers=4;
    IntPtr device;
    readonly IntPtr[] headers=new IntPtr[Buffers];
    AutoResetEvent ready;
    Thread thread;
    volatile bool open;
    public bool Open{get{return open;}}
    public void Start(Action<byte[]> chunk,Action<string> failed){
        if(open)return;
        ready=new AutoResetEvent(false);
        var format=WinMM.WaveFormat.Live();
        try{
            WinMM.Check(WinMM.waveInOpen(out device,WinMM.WaveMapper,ref format,ready.SafeWaitHandle.DangerousGetHandle(),IntPtr.Zero,WinMM.CallbackEvent),
                "Could not open the microphone. Check that one is connected and that Windows lets desktop apps use it");
            for(int i=0;i<Buffers;i++){
                headers[i]=WinMM.NewHeader(LivePcm.ChunkBytes);
                WinMM.Check(WinMM.waveInPrepareHeader(device,headers[i],WinMM.HeaderSize),"Could not prepare the microphone");
                WinMM.Check(WinMM.waveInAddBuffer(device,headers[i],WinMM.HeaderSize),"Could not prepare the microphone");
            }
            open=true;
            WinMM.Check(WinMM.waveInStart(device),"Could not start the microphone");
        }catch{Close();throw;}
        thread=new Thread(delegate(){Pump(chunk,failed);}){IsBackground=true,Name="Live microphone"};
        thread.Start();
    }
    void Pump(Action<byte[]> chunk,Action<string> failed){
        int next=0;
        try{
            while(open){
                ready.WaitOne(100);
                while(open){
                    var h=WinMM.Read(headers[next]);
                    if((h.Flags&WinMM.Done)==0)break;
                    if(h.Recorded>0){
                        var pcm=new byte[h.Recorded];
                        Marshal.Copy(h.Data,pcm,0,pcm.Length);
                        chunk(pcm);
                    }
                    h.Flags&=~WinMM.Done;h.Recorded=0;
                    Marshal.StructureToPtr(h,headers[next],false);
                    if(open)WinMM.Check(WinMM.waveInAddBuffer(device,headers[next],WinMM.HeaderSize),"The microphone stopped");
                    next=(next+1)%Buffers;
                }
            }
        }catch(Exception e){if(open){open=false;failed(e.Message);}}
    }
    public void Stop(){
        if(!open && device==IntPtr.Zero)return;
        open=false;
        var t=thread;thread=null;
        if(device!=IntPtr.Zero)WinMM.waveInReset(device);
        if(ready!=null)ready.Set();
        if(t!=null && t!=Thread.CurrentThread)t.Join(1000);
        Close();
    }
    void Close(){
        open=false;
        if(device!=IntPtr.Zero){
            WinMM.waveInReset(device);
            for(int i=0;i<Buffers;i++)if(headers[i]!=IntPtr.Zero)WinMM.waveInUnprepareHeader(device,headers[i],WinMM.HeaderSize);
            WinMM.waveInClose(device);device=IntPtr.Zero;
        }
        for(int i=0;i<Buffers;i++){WinMM.Free(headers[i]);headers[i]=IntPtr.Zero;}
        if(ready!=null){ready.Dispose();ready=null;}
    }
    public void Dispose(){Stop();}
}

// The default speaker through waveOut: each chunk is one buffer queued after
// the last; finished buffers are freed on the next call. Drop is waveOutReset.
sealed class WaveOutSpeaker : ILiveSpeaker {
    IntPtr device;
    readonly List<IntPtr> queued=new List<IntPtr>();
    readonly object gate=new object();
    public WaveOutSpeaker(){
        var format=WinMM.WaveFormat.Live();
        WinMM.Check(WinMM.waveOutOpen(out device,WinMM.WaveMapper,ref format,IntPtr.Zero,IntPtr.Zero,WinMM.CallbackNull),
            "Could not open the speaker");
    }
    public void Play(byte[] pcm){
        lock(gate){
            if(device==IntPtr.Zero)return;
            Reclaim(false);
            var header=WinMM.NewHeader(pcm.Length);
            Marshal.Copy(pcm,0,WinMM.Read(header).Data,pcm.Length);
            if(WinMM.waveOutPrepareHeader(device,header,WinMM.HeaderSize)!=0){WinMM.Free(header);return;}
            if(WinMM.waveOutWrite(device,header,WinMM.HeaderSize)!=0){
                WinMM.waveOutUnprepareHeader(device,header,WinMM.HeaderSize);WinMM.Free(header);return;
            }
            queued.Add(header);
        }
    }
    public void Drop(){
        lock(gate){
            if(device==IntPtr.Zero)return;
            WinMM.waveOutReset(device);
            Reclaim(true);
        }
    }
    // Free the buffers Windows is done with (all of them after a reset).
    void Reclaim(bool all){
        for(int i=queued.Count-1;i>=0;i--){
            var h=queued[i];
            if(!all && (WinMM.Read(h).Flags&WinMM.Done)==0)continue;
            WinMM.waveOutUnprepareHeader(device,h,WinMM.HeaderSize);
            WinMM.Free(h);queued.RemoveAt(i);
        }
    }
    public void Dispose(){
        lock(gate){
            if(device==IntPtr.Zero)return;
            WinMM.waveOutReset(device);Reclaim(true);
            WinMM.waveOutClose(device);device=IntPtr.Zero;
        }
    }
}
