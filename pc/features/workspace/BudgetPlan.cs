using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text.RegularExpressions;

// One isolated scenario. The source lines are immutable, including whitespace
// and unedited amounts. Percentages always refer to the original row.
sealed class BudgetPlan {
    public const int Limit=100;
    public const decimal Maximum=999999999.99m;
    public const string Sample="Rent\t1800\r\nTravel\t600\r\nSupplies\t400\r\nSoftware\t200";
    static readonly CultureInfo Invariant=CultureInfo.InvariantCulture;
    readonly string[] source,labels;
    readonly decimal[] original,current;
    readonly Stack<Change> history=new Stack<Change>();
    struct Change {public int Index; public decimal Amount; public decimal[] Group;}
    public int Count {get{return current.Length;}}
    public int Selected {get;private set;}
    public decimal Total {get{return current.Sum();}}
    public decimal Start {get{return original.Sum();}}
    public bool Changed {get{return !original.SequenceEqual(current);}}
    public bool CanUndo {get{return history.Count>0;}}
    public string Label(int i){return labels[i];}
    public decimal Before(int i){return original[i];}
    public decimal Amount(int i){return current[i];}
    public static string Number(decimal n){return n.ToString("0.00",Invariant);}

    public BudgetPlan(string text){
        source=text.Split('\n');
        int n=source.Length;
        if(source[n-1].Length==0)n--;
        if(n<2 || n>Limit)throw new FormatException("Select 2 to 100 complete rows, without headings.");
        labels=new string[n];original=new decimal[n];
        var names=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for(int i=0;i<n;i++){
            string line=source[i].TrimEnd('\r');
            int tab=line.IndexOf('\t');
            if(tab<1 || tab!=line.LastIndexOf('\t'))throw new FormatException("Row "+(i+1)+" needs a label and amount separated by a tab.");
            string name=line.Substring(0,tab).Trim();
            if(name.Length==0 || name.Length>64 || "=+-@".IndexOf(name[0])>=0 ||
               name.Any(c=>Char.IsControl(c) || Char.IsSurrogate(c) || Char.GetUnicodeCategory(c)==UnicodeCategory.Format) ||
               !names.Add(name))throw new FormatException("Give row "+(i+1)+" a short, unique text label.");
            labels[i]=name;
            if(!Money(line.Substring(tab+1).Trim(),out original[i]) || original[i]>Maximum)
                throw new FormatException("Check the amount in row "+(i+1)+". Use 0 to 999999999.99 without currency signs or commas.");
        }
        current=(decimal[])original.Clone();
    }
    public bool CanPreview(string request){
        // Percentages use original amounts. Totals and splits use current
        // amounts. Keep both and a separate undo history for the dry run.
        var copy=new BudgetPlan(String.Join("\n",source));
        current.CopyTo(copy.current,0);
        copy.Select(Selected);
        return Accepts(request) && copy.TryRequest(request)==null;
    }
    static bool Money(string s,out decimal value){
        value=0;
        return Regex.IsMatch(s,@"\A[0-9]{1,11}(?:\.[0-9]{1,2})?\z") &&
            Decimal.TryParse(s,NumberStyles.AllowDecimalPoint,Invariant,out value);
    }
    public void Select(int i){
        if(i<0 || i>=Count)throw new ArgumentOutOfRangeException();
        Selected=i;
    }
    public void Set(int i,decimal amount,bool continuing=false){
        if(i<0 || i>=Count || amount<0 || amount>Maximum || Decimal.Round(amount,2)!=amount)
            throw new ArgumentOutOfRangeException();
        Selected=i;
        if(current[i]==amount)return;
        if(!continuing || history.Count==0 || history.Peek().Index!=i || history.Peek().Group!=null)
            history.Push(new Change{Index=i,Amount=current[i]});
        current[i]=amount;
    }
    public void Undo(){
        if(!CanUndo)return;
        var edit=history.Pop();Selected=edit.Index;
        if(edit.Group!=null)edit.Group.CopyTo(current,0);
        else current[Selected]=edit.Amount;
    }
    public void Reset(){
        original.CopyTo(current,0);history.Clear();
    }
    public decimal Scaled(int percent){
        if(percent<0 || percent>200)throw new ArgumentOutOfRangeException();
        return Decimal.Round(original[Selected]*percent/100,2,MidpointRounding.AwayFromZero);
    }

    static Match Request(string request){
        return Regex.Match(request.Trim(),
            @"\A(?:what if (?:we )?)?(?:(cut|raise) (.+) by ([0-9]{1,3})%|set (.+) to ([0-9.]+)|total ([0-9.]+)|get to ([0-9.]+) without changing (.+))\??\z",
            RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    }
    public static bool Accepts(string request){
        return request.Length<=180 && Request(request).Success;
    }
    // Allocate the remaining cents in proportion to the current preview.
    // Both factors have at most 13 digits. Decimal holds their product exactly.
    string Distribute(decimal target,string name,out string note){
        note=null;
        int keep=-1;
        for(int i=0;i<Count;i++){
            if(!String.Equals(labels[i],name,StringComparison.OrdinalIgnoreCase) &&
               !String.Equals(labels[i]+"?",name,StringComparison.OrdinalIgnoreCase))continue;
            if(keep>=0)return "Two names match. Try the exact row name without a final question mark.";
            keep=i;
        }
        if(keep<0)return "Use the exact name of the row to keep unchanged.";
        if(target==Total){note="The preview already has that total.";return null;}
        decimal available=(target-current[keep])*100,weight=(Total-current[keep])*100;
        if(available<0)return "The amount you want to keep exceeds that total.";
        if(weight==0)return "All other rows are zero. Set an amount on another row first.";

        var next=(decimal[])current.Clone();
        var remainders=new decimal[Count];
        decimal left=available;
        for(int i=0;i<Count;i++){
            if(i==keep)continue;
            decimal product=available*(current[i]*100);
            remainders[i]=product%weight;
            decimal cents=(product-remainders[i])/weight;
            left-=cents;
            next[i]=cents/100;
        }
        // Largest remainders first. Stable ordering breaks ties by source row.
        foreach(int i in Enumerable.Range(0,Count).Where(i=>remainders[i]>0)
            .OrderByDescending(i=>remainders[i]).Take((int)left))next[i]+=0.01m;
        if(next.Any(n=>n>Maximum))return "That split would exceed the row limit. Try a smaller total.";
        if(next.Sum()!=target)return "Could not reach that total. The preview is unchanged.";
        history.Push(new Change{Index=Selected,Group=(decimal[])current.Clone()});
        next.CopyTo(current,0);
        note=labels[keep]+" stayed at "+Number(current[keep])+". The other rows share the rest in proportion to their previous amounts, rounded to cents.";
        return null;
    }

    // All-or-nothing. Never guess between labels or silently cap impossible totals.
    public string TryRequest(string request){
        string note;
        return TryRequest(request,out note);
    }
    public string TryRequest(string request,out string note){
        note=null;
        const string help="Try “cut travel by 10%”, “set travel to 500” or “total 2800” with the row to adjust selected.";
        if(request.Length>180)return help;
        var match=Request(request);
        if(!match.Success)return help;
        var g=match.Groups;
        int index=Selected;decimal amount;
        if(g[7].Success){
            if(!Money(g[7].Value,out amount))return help;
            return Distribute(amount,g[8].Value.Trim(),out note);
        }
        if(g[6].Success){
            if(!Money(g[6].Value,out amount))return help;
            amount-=Total-current[index];
            if(amount<0 || amount>Maximum)return "The selected row cannot reach that total alone. Try another row or total.";
        }else{
            string name=(g[2].Success?g[2]:g[4]).Value.Trim();
            index=Array.FindIndex(labels,s=>String.Equals(s,name,StringComparison.OrdinalIgnoreCase));
            if(index<0)return "Use the exact name of a row in this table.";
            if(g[3].Success){
                int percent=Int32.Parse(g[3].Value,Invariant);
                if(percent>100)return "Choose a change between 0% and 100%.";
                if(g[1].Value.Equals("cut",StringComparison.OrdinalIgnoreCase))percent=-percent;
                amount=Decimal.Round(original[index]*(100+percent)/100,2,MidpointRounding.AwayFromZero);
            }else if(!Money(g[5].Value,out amount))return help;
        }
        if(amount>Maximum)return "The proposed amount exceeds the row limit.";
        Set(index,amount);return null;
    }
    public string Render(){
        var lines=(string[])source.Clone();
        for(int i=0;i<Count;i++){
            if(current[i]==original[i])continue;
            string line=lines[i];
            int start=line.IndexOf('\t')+1;
            while(Char.IsWhiteSpace(line[start]))start++;
            lines[i]=line.Substring(0,start)+Number(current[i])+line.Substring(line.TrimEnd().Length);
        }
        return String.Join("\n",lines);
    }
}
