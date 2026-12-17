using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;

// The decisions of a Guide follow-up (issue 9), with no window or process, so
// pc/check/followup runs them on any OS (pc/tests/test_follow_up_rules.py).
// pc/features/GuideAct.cs applies them; pc/freefall_pc/features/guide_act.py
// runs the step.

// One control Guide pointed at: the element-table entry the pointer came from,
// the app instance and window it was in, and the state it was seen in.
sealed class GuideTarget {
    public string Name="", Role="", AutomationId="", State;   // State: "on", "off", "mixed" or null (not reported)
    public string Identity="", App="";                         // pid-starttime of the app instance, its name
    public int[] Rect, Frame;                                  // frame pixels; the frame's size
    public double[] Region;                                    // the shared app's screen region, physical pixels
    public double[] Window;                                    // the app's main window as the UI saw it then, or null
    public DateTime At;
}

// What a short follow-up asks: "on", "off" or "press" ("do that"), and the control's name when it gives one.
sealed class FollowUpAsk {
    public string Want, Name;
}

static class GuideActRules {
    public const int MaxTargets=5;
    public static readonly TimeSpan Lifetime=TimeSpan.FromMinutes(10);
    public const double MovePx=4;

    static readonly string[] Lead={"please ","ok ","okay ","yes ","yes, ","now ","and ","then ","can you ","could you ","go ahead and "};
    static readonly string[] Tail={" please"," for me"," now"," then"," too"};
    const string That=@"(?:it|that|this|that one|this one|the one you showed|the one you pointed at)";
    const string Name=@"(?:the )?(.{2,80}?)";
    static readonly Regex[] Forms={
        new Regex(@"^(?:turn|switch|set) "+That+@" (on|off)$"),
        new Regex(@"^(?:turn|switch) (on|off) "+That+@"$"),
        new Regex(@"^(?:turn|switch) (on|off) "+Name+@"$"),
        new Regex(@"^(?:turn|switch|set) "+Name+@" (on|off)$"),
        new Regex(@"^(enable|check|tick|select|activate|disable|uncheck|untick|deactivate)(?: "+That+@")?$"),
        new Regex(@"^(enable|check|tick|select|activate|disable|uncheck|untick|deactivate) "+Name+@"$"),
        new Regex(@"^(?:do|press|click) "+That+@"$"),
        new Regex(@"^(?:press|click) "+Name+@"$"),
    };

    // The follow-up a request is, or null when it is not one (it then runs as a normal task).
    public static FollowUpAsk Parse(string text){
        var t=" "+String.Join(" ",(text??"").ToLowerInvariant().Split((char[])null,StringSplitOptions.RemoveEmptyEntries))+" ";
        t=t.Trim().TrimEnd('.','!','?').Trim();
        if(t.Length==0 || t.Length>100)return null;
        for(bool again=true;again;){
            again=false;
            foreach(var l in Lead)if(t.StartsWith(l)){t=t.Substring(l.Length).Trim();again=true;}
            foreach(var x in Tail)if(t.EndsWith(x)){t=t.Substring(0,t.Length-x.Length).Trim();again=true;}
        }
        if(t=="do that" || t=="do it" || t=="go ahead")return new FollowUpAsk{Want="press"};
        for(int i=0;i<Forms.Length;i++){
            var m=Forms[i].Match(t);
            if(!m.Success)continue;
            var ask=new FollowUpAsk();
            switch(i){
                case 0: case 1: ask.Want=m.Groups[1].Value;break;
                case 2: ask.Want=m.Groups[1].Value;ask.Name=m.Groups[2].Value;break;
                case 3: ask.Name=m.Groups[1].Value;ask.Want=m.Groups[2].Value;break;
                case 4: ask.Want=Verb(m.Groups[1].Value);break;
                case 5: ask.Want=Verb(m.Groups[1].Value);ask.Name=m.Groups[2].Value;break;
                case 6: ask.Want="press";break;
                default: ask.Want="press";ask.Name=m.Groups[1].Value;break;
            }
            if(ask.Name!=null && Regex.IsMatch(ask.Name,"^"+That+"$"))ask.Name=null;
            return ask;
        }
        return null;
    }
    static string Verb(string v){
        return v=="disable" || v=="uncheck" || v=="untick" || v=="deactivate"?"off":"on";
    }

    static string Key(string s){return String.Join(" ",(s??"").ToLowerInvariant().Split((char[])null,StringSplitOptions.RemoveEmptyEntries));}
    static bool Toggles(string role){return role=="checkbox" || role=="switch";}
    static bool Option(string role){return role=="radio" || role=="radiobutton";}

    // Pick the target and the step for a follow-up. Returns null with chosen and want set,
    // or a sentence for the person (which one, or why not) with chosen null. An ask that
    // names no control Guide pointed at returns null with chosen null: not a follow-up.
    public static string Resolve(IList<GuideTarget> targets,FollowUpAsk ask,out GuideTarget chosen,out string want){
        chosen=null;want=null;
        if(targets==null || targets.Count==0 || ask==null)return null;
        var fits=targets.ToList();
        if(ask.Name!=null){
            var key=Key(ask.Name);
            fits=targets.Where(t=>Key(t.Name)==key).ToList();
            if(fits.Count==0)fits=targets.Where(t=>key.Length>=3 && Key(t.Name).Contains(key)).ToList();
            if(fits.Count==0)return null;
        }
        if(fits.Count>1){
            var names=fits.Select(t=>t.Name).Distinct(StringComparer.OrdinalIgnoreCase).ToList();
            if(names.Count<fits.Count)return "Guide pointed at more than one control called "+fits[0].Name+". Ask Guide to point at the one you mean.";
            return "Guide pointed at "+fits.Count+" controls: "+String.Join(", ",names.Take(names.Count-1))+" and "+names.Last()+
                ". Say which one, for example turn on "+names[0]+".";
        }
        var t0=fits[0];
        string w=ask.Want;
        if(Toggles(t0.Role)){
            if(w=="press"){
                if(t0.State=="on")w="off";
                else if(t0.State=="off")w="on";
                else return "Say turn it on or turn it off.";
            }
        }else if(Option(t0.Role)){
            if(w=="off")return "An option is turned off by choosing another one. Ask Guide to point at that one.";
            w="on";
        }else if(t0.Role=="button"){
            if(w=="off")return t0.Name+" is a button. Say press it to press it once.";
            w="press";
        }else return null;
        chosen=t0;want=w;
        return null;
    }

    // Why a target no longer stands for the control Guide pointed at, or null while it does.
    // selected: the app chosen now. alive: that process is still the same instance.
    // window: the app's main window now, or null when it cannot be read.
    public static string Expired(GuideTarget t,string selected,bool alive,double[] window,DateTime now){
        string again=", so nothing was done. Ask Guide again.";
        if(now-t.At>Lifetime)return "Guide pointed at "+t.Name+" more than 10 minutes ago"+again;
        if(selected!=t.Identity || !alive)return "The app changed since Guide pointed at "+t.Name+again;
        if(t.Window==null || window==null || window.Length!=4 || t.Window.Length!=4)return "Freefall cannot check the window of "+t.App+again;
        for(int i=0;i<4;i++)if(Math.Abs(window[i]-t.Window[i])>MovePx)return "The window moved since Guide pointed at "+t.Name+again;
        return null;
    }

    // Keep a new pointer: the same control replaces its older entry; the newest few are kept.
    public static void Keep(List<GuideTarget> targets,GuideTarget t){
        targets.RemoveAll(o=>o.Role==t.Role && Key(o.Name)==Key(t.Name) && o.AutomationId==t.AutomationId && o.Identity==t.Identity);
        targets.Add(t);
        while(targets.Count>MaxTargets)targets.RemoveAt(0);
    }

    // The task text the approval shows; the worker requires the same (guide_act.act_text).
    public static string ActText(GuideTarget t,string want){
        string q="\""+t.Name.Replace("\\","\\\\").Replace("\"","\\\"")+"\"";
        return want=="press"?"Press "+t.Role+" "+q:"Turn "+want+" "+t.Role+" "+q;
    }
}
