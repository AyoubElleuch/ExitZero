package solution
type Resource struct { ID, Owner, Kind string; Preserve bool }
func CleanupPlan(owner string, resources []Resource) ([]string,error) {
    out:=[]string{};for _,r:=range resources {out=append(out,r.ID)};return out,nil
}
