package solution
import ("testing";"reflect")
func TestFirstAndRetry(t *testing.T) {
    s:=map[string]int{};seen:=map[string]bool{}
    a,e:=ApplyEvent(s,seen,Event{"id","jobs",2});if !a||e!=nil||s["jobs"]!=2||!seen["id"]{t.Fatal("initial")}
    a,e=ApplyEvent(s,seen,Event{"id","jobs",20});if a||e!=nil||s["jobs"]!=2{t.Fatal("retry changed state")}
}
func TestGlobalIdentity(t *testing.T) {
    s:=map[string]int{};seen:=map[string]bool{"new":false}
    a,e:=ApplyEvent(s,seen,Event{"new","a",4});if !a||e!=nil{t.Fatal("false marker")}
    a,e=ApplyEvent(s,seen,Event{"new","b",5});if a||e!=nil||s["b"]!=0{t.Fatal("duplicate across keys")}
    a,e=ApplyEvent(s,seen,Event{"other","a",3});if !a||e!=nil||s["a"]!=7{t.Fatal("distinct event")}
}
func TestInvalidAtomic(t *testing.T) {
    for _,ev:=range []Event{{"","x",1},{"x","",1},{"x","x",0},{"duplicate","x",-1}} {s:=map[string]int{"k":7};seen:=map[string]bool{"duplicate":true};a,e:=ApplyEvent(s,seen,ev);if a||e==nil||!reflect.DeepEqual(s,map[string]int{"k":7})||!reflect.DeepEqual(seen,map[string]bool{"duplicate":true}){t.Fatal("invalid mutated state")}}
}
func TestNilMaps(t *testing.T) {
    if a,e:=ApplyEvent(nil,map[string]bool{},Event{"x","y",1});a||e==nil{t.Fatal("nil state")}
    if a,e:=ApplyEvent(map[string]int{},nil,Event{"x","y",1});a||e==nil{t.Fatal("nil seen")}
}
