using System;
using System.Globalization;

// All edits are to a caption. The seven source rows never change.
sealed class VisitWeek {
    public const int Days=7;
    readonly int[] totals,schools;
    public VisitWeek(int[] all,int[] groups){
        if(all.Length!=Days || groups.Length!=Days)throw new ArgumentException();
        totals=(int[])all.Clone();
        schools=(int[])groups.Clone();
        for(int i=0;i<Days;i++)
            if(schools[i]<0 || schools[i]>totals[i])throw new ArgumentException();
    }
    public static VisitWeek Sample(){
        return new VisitWeek(new[]{1150,1340,1230,1490,1620,2460,1680},new[]{100,150,80,160,0,760,100});
    }
    public static string Day(int index){
        return CultureInfo.CurrentCulture.DateTimeFormat.GetDayName((DayOfWeek)((index+1)%Days));
    }
    public int Total(int i){return totals[i];}
    public int School(int i){return schools[i];}
    public int Scenario(int i,int percent){
        if(percent<0 || percent>100)throw new ArgumentOutOfRangeException("percent");
        return totals[i]-schools[i]+(int)((schools[i]*(long)percent+50)/100);
    }
    public string Summary(int i){
        return String.Format("{0} · {1:N0} visits including {2:N0} school visits",Day(i),Total(i),School(i));
    }
    public string Caption(int i){
        if(i==0)return Summary(i);
        return String.Format("{0} to {1}. Visits went from {2:N0} to {3:N0} ({4:+#,0;-#,0;0}). School visits went from {5:N0} to {6:N0} ({7:+#,0;-#,0;0}).",
            Day(i-1),Day(i),Total(i-1),Total(i),Total(i)-Total(i-1),
            School(i-1),School(i),School(i)-School(i-1));
    }
}
