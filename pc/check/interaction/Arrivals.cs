using System;

static partial class Program {
    static void CheckArrivals(){
        Expect(new ArrivalModel(32,0,4,false).Overflow==24);
        Expect(new ArrivalModel(32,6,4,false).Overflow==0);
        for(int riders=1;riders<=40;riders++)
        for(int delay=0;delay<=40;delay++)
        for(int rate=1;rate<=10;rate++)
        foreach(bool side in new[]{true,false}){
            var sample=new ArrivalModel(riders,delay,rate,side);
            Expect(sample.Main+sample.Side+sample.Admitted==riders*2);
            Expect(sample.Admitted==Math.Min(riders,delay*rate));
            Expect(sample.Side==(side?riders:0));
            Expect(sample.Overflow==Math.Max(0,sample.Main-40));
            int later=delay+sample.WaitToFit;
            Expect(new ArrivalModel(riders,later,rate,side).Overflow==0);
            if(later>delay)Expect(new ArrivalModel(riders,later-1,rate,side).Overflow>0);
        }
    }
}
