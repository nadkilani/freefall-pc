using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading.Tasks;

partial class Desktop {
    static bool ValidInput(string key){
        return String.IsNullOrEmpty(key) || Regex.IsMatch(key,@"\A[\p{L}][\p{L}0-9 ]{0,31}\z");
    }
    static TaughtStep TemplateStep(TaughtStep s){
        return new TaughtStep{App=s.App,Slot=s.Slot,Role=s.Role,Input=s.Input,
            Label=String.IsNullOrEmpty(s.Input)?s.Label:""};
    }
    static bool ValidAnswer(string value){
        return !String.IsNullOrWhiteSpace(value) && value.Length<=96 &&
            !Regex.IsMatch(value,@"[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]|[^\S ]|[.!?]\s*\z");
    }
    static TaughtStep[] BindInputs(IEnumerable<TaughtStep> template,IDictionary<string,string> answers){
        return template.Select(step=>{
            var s=TemplateStep(step);
            if(!String.IsNullOrEmpty(s.Input)){
                string value;
                if(!ValidInput(s.Input) || !answers.TryGetValue(s.Input,out value) ||
                    !ValidAnswer(value))
                    throw new ArgumentException("Enter one exact label without trailing punctuation for "+s.Input+".");
                s.Label=value.Trim();
            }
            return s;
        }).ToArray();
    }
    Task Check_WorkflowInputs(){
        var a=TemplateStep(new TaughtStep{App="demo",Role="button",Label="original",Input="client",Slot=1});
        var resolved=BindInputs(new[]{a,a},new Dictionary<string,string>{{"client","chosen"}});
        if(a.Label!="" || resolved.Any(s=>s.Label!="chosen" || s.Role!="button" || s.Slot!=1))
            throw new Exception("Input binding");
        foreach(var bad in new[]{"","click\nnext","item.","a\u202Eb","a\u00a0b",new string('x',97)}){
            try{BindInputs(new[]{a},new Dictionary<string,string>{{"client",bad}});}
            catch(ArgumentException){continue;}
            throw new Exception("Invalid input accepted");
        }
        return Task.FromResult(0);
    }
}
