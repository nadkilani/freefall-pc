using System;

// Snapshot at the instant the second group steps off its bus. The two
// queues are independent. No estimate of safe occupancy is made.
sealed class ArrivalModel {
    public const string Question="What happens here if both school buses arrive at ten?";
    public static bool Starts(string request){
        string q=ChartCommand.Normalize(request);
        return String.Equals(q,ChartCommand.Normalize(Question),StringComparison.OrdinalIgnoreCase) ||
            String.Equals(q,"rehearse arrivals",StringComparison.OrdinalIgnoreCase);
    }
    public enum Action { Unknown, Split, Stagger, Together, Staffing }
    public static Action Follow(string request){
        switch(ChartCommand.Normalize(request).ToLowerInvariant()){
            case "keep the arrivals open the side entrance instead":
            case "try both doors":return Action.Split;
            case "move the second bus six minutes later":return Action.Stagger;
            case "keep the arrivals":
            case "both buses at ten":return Action.Together;
            case "who will be at that door":
            case "draft a staffing request":return Action.Staffing;
            default:return Action.Unknown;
        }
    }
    public const int Capacity=40;
    public readonly int Main,Side,Admitted,Overflow,WaitToFit;
    public ArrivalModel(int riders,int minutes,int rate,bool secondDoor){
        if(riders<1 || riders>Capacity || minutes<0 || minutes>Capacity || rate<1 || rate>10)
            throw new ArgumentOutOfRangeException();
        Admitted=Math.Min(riders,minutes*rate);
        Side=secondDoor?riders:0;
        Main=2*riders-Side-Admitted;
        Overflow=Math.Max(0,Main-Capacity);
        WaitToFit=(Overflow+rate-1)/rate;
    }
}
