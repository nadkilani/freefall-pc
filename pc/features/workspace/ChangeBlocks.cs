using System;
using System.Collections.Generic;

// Each range indexes the complete text in one of the two review boxes.
// Keep line terminators so a missing final newline is still a visible edit.
sealed class ChangeBlock {
    public int Before, Removed, After, Added;

    sealed class Lines {
        public readonly List<int> Offset=new List<int>{0};
        public readonly List<string> Text=new List<string>();
        public Lines(string value){
            int start=0;
            for(int i=0;i<value.Length;i++){
                if(value[i]=='\r' && i+1<value.Length && value[i+1]=='\n')i++;
                if(value[i]!='\n' && value[i]!='\r' && i+1<value.Length)continue;
                Text.Add(value.Substring(start,i+1-start));
                start=i+1;Offset.Add(start);
            }
        }
    }

    public static List<ChangeBlock> Between(string before,string after){
        var result=new List<ChangeBlock>();
        if(before==after)return result;
        var a=new Lines(before);var b=new Lines(after);
        int start=0,n=a.Text.Count,m=b.Text.Count;
        while(start<n && start<m && a.Text[start]==b.Text[start])start++;
        while(n>start && m>start && a.Text[n-1]==b.Text[m-1]){n--;m--;}
        Action<int,int,int,int> add=(i,j,endA,endB)=>result.Add(new ChangeBlock{
            Before=a.Offset[i],Removed=a.Offset[endA]-a.Offset[i],
            After=b.Offset[j],Added=b.Offset[endB]-b.Offset[j]});
        n-=start;m-=start;
        // Keep long, heavily rewritten documents responsive. Never omit the
        // middle when it is too large to split into individual changes.
        if(n==0 || m==0 || (long)(n+1)*(m+1)>1000000){
            add(start,start,start+n,start+m);
            return result;
        }
        var common=new int[n+1,m+1];
        for(int i=n-1;i>=0;i--)
            for(int j=m-1;j>=0;j--)
                common[i,j]=a.Text[start+i]==b.Text[start+j]?1+common[i+1,j+1]:Math.Max(common[i+1,j],common[i,j+1]);
        int x=0,y=0;
        while(x<n || y<m){
            int left=x,right=y;
            while(x<n || y<m){
                if(x<n && y<m && a.Text[start+x]==b.Text[start+y])break;
                if(y==m || (x<n && common[x+1,y]>=common[x,y+1]))x++;
                else y++;
            }
            if(left!=x || right!=y)add(start+left,start+right,start+x,start+y);
            if(x<n && y<m){x++;y++;}
        }
        return result;
    }
}
