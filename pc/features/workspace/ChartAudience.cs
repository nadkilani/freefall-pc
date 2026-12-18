using System.Linq;

// The presentation has no reference to the source table or the editor.
sealed class ChartAudience {
    public readonly string Heading,Caption;
    public readonly string[] Names;
    public readonly int[] Totals;

    public ChartAudience(CountTable data,int selected,int? baseline,bool brief,bool all){
        int other=baseline??(selected-1);
        var rows=all?Enumerable.Range(0,data.Count).ToArray():
            other<0?new[]{selected}:new[]{other,selected};
        Names=rows.Select(data.Name).ToArray();
        Totals=rows.Select(data.Total).ToArray();
        Heading=data.Whole;
        Caption=data.Caption(selected,baseline,brief);
    }
}
