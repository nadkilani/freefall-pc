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
    struct Change {public int Index; public decimal Amount;}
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
        if(!continuing || history.Count==0 || history.Peek().Index!=i)history.Push(new Change{Index=i,Amount=current[i]});
        current[i]=amount;
    }
    public void Undo(){
        if(!CanUndo)return;
        var edit=history.Pop();Selected=edit.Index;current[Selected]=edit.Amount;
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
            @"\A(?:what if (?:we )?)?(?:(cut|raise) (.+) by ([0-9]{1,3})%|set (.+) to ([0-9.]+)|total ([0-9.]+))\??\z",
            RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    }
    public static bool Accepts(string request){
        return request.Length<=180 && Request(request).Success;
    }
    // All-or-nothing. Never guess between labels or silently cap impossible totals.
    public string TryRequest(string request){
        const string help="Try “cut travel by 10%”, “set travel to 500” or “total 2800” with the row to adjust selected.";
        if(request.Length>180)return help;
        var match=Request(request);
        if(!match.Success)return help;
        var g=match.Groups;
        int index=Selected;decimal amount;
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
