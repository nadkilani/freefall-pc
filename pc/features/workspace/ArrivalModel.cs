using System;

// Snapshot at the instant the second group steps off its bus. The two
// queues are independent. No estimate of safe occupancy is made.
sealed class ArrivalModel {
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
