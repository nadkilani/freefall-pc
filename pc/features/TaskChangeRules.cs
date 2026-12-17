using System;
using System.Collections.Generic;

// Decisions about changing a task, as pure functions: where Resume may continue a
// paused task (issue 2, pc/features/ResumeTarget.cs) and what a change of a running
// task kept (issue 7, pc/features/Correction.cs). Only System types, so
// pc/tests/test_resume.py builds and runs it on Linux.

// Where Resume may continue a paused task.
enum ResumeAt {
    Same,   // the app instance it was paused in, still running: Resume asks for approval as before
    Other,  // another running app the person chose after the first one closed: approval names it
    Gone,   // the chosen instance was closed or replaced: choose the app again first
    None    // no app chosen
}

static class TaskChange {
    // paused: the paused task's app instance ("pid-starttime"). selected: the instance chosen
    // now. pausedAlive, selectedAlive: that instance still runs (same process and start time).
    // Resume never continues in another instance by itself: a replaced app keeps its name but
    // not its identity, so it is Gone until the person chooses it again.
    public static ResumeAt Resume(string paused,string selected,bool pausedAlive,bool selectedAlive){
        if(String.IsNullOrEmpty(selected))return ResumeAt.None;
        if(selected==paused)return pausedAlive?ResumeAt.Same:ResumeAt.Gone;
        return selectedAlive?ResumeAt.Other:ResumeAt.Gone;
    }

    // The facts of an applied change: "1 step kept", "1 step to check on screen",
    // "1 step dropped". Counts the worker reported; a list it left out is unknown and
    // not shown, never shown as 0.
    public static string[] Record(int done,int uncertain,int notStarted){
        var facts=new List<string>();
        if(done>0)facts.Add(Steps(done)+" kept");
        if(uncertain>0)facts.Add(Steps(uncertain)+" to check on screen");
        if(notStarted>0)facts.Add(Steps(notStarted)+" dropped");
        if(facts.Count==0)facts.Add("No steps ran yet");
        return facts.ToArray();
    }
    static string Steps(int n){return n+(n==1?" step":" steps");}

    // Text sent while a task runs changes that task only when the app and mode chosen now
    // are the ones it was approved for. Anything else is a new task with its own approval.
    public static bool SameTask(string runningIdentity,int runningMode,string chosenIdentity,int chosenMode){
        return runningIdentity!=null && runningIdentity==chosenIdentity && runningMode==chosenMode;
    }
}
