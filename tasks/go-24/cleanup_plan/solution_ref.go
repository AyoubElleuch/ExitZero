package solution
import ("errors";"sort")
type Resource struct { ID, Owner, Kind string; Preserve bool }
func CleanupPlan(owner string, resources []Resource) ([]string,error) {
    if owner=="" {return nil,errors.New("empty owner")}
    rank:=map[string]int{"workload":0,"network":1,"volume":2}
    selected:=[]Resource{}; seen:=map[string]bool{}
    for _,r:=range resources {if r.Owner!=owner||r.Preserve{continue}; _,ok:=rank[r.Kind]; if !ok||r.ID==""||seen[r.ID]{return nil,errors.New("invalid resource")};seen[r.ID]=true;selected=append(selected,r)}
    sort.Slice(selected,func(i,j int)bool{a,b:=selected[i],selected[j];if rank[a.Kind]!=rank[b.Kind]{return rank[a.Kind]<rank[b.Kind]};return a.ID<b.ID})
    out:=make([]string,0,len(selected));for _,r:=range selected{out=append(out,r.ID)};return out,nil
}
