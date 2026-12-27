package solution
import ("testing";"reflect")
func TestOwnership(t *testing.T) {
    got,e:=CleanupPlan("d1",[]Resource{{"foreign","d2","volume",false},{"mine","d1","workload",false},{"external","","network",false}})
    if e!=nil||!reflect.DeepEqual(got,[]string{"mine"}){t.Fatalf("%v %v",got,e)}
}
func TestPreservation(t *testing.T) {
    got,e:=CleanupPlan("d",[]Resource{{"p","d","volume",true},{"","d","unknown",true},{"","other","unknown",false}})
    if e!=nil||got==nil||len(got)!=0{t.Fatalf("preserved resources: %v %v",got,e)}
}
func TestOrderAndInput(t *testing.T) {
    in:=[]Resource{{"v","d","volume",false},{"z","d","workload",false},{"n","d","network",false},{"a","d","workload",false}}
    before:=append([]Resource(nil),in...)
    got,e:=CleanupPlan("d",in);if e!=nil||!reflect.DeepEqual(got,[]string{"a","z","n","v"})||!reflect.DeepEqual(in,before){t.Fatalf("bad plan %v %v",got,e)}
}
func TestInvalidCandidate(t *testing.T) {
    for _,in:=range [][]Resource{{{"","d","volume",false}},{{"x","d","UNKNOWN",false}},{{"x","d","network",false},{"x","d","workload",false}}} {got,e:=CleanupPlan("d",in);if got!=nil||e==nil{t.Fatal("invalid plan accepted")}}
    if got,e:=CleanupPlan("",nil);got!=nil||e==nil{t.Fatal("empty owner accepted")}
}
