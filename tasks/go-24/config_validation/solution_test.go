package solution
import "testing"
func TestValidBoundaries(t *testing.T) {
    for _,cfg:=range []Config{{"docker",1,120,true},{"podman",65535,1,true},{"kubernetes",443,60,false}} {if e:=ValidateConfig(cfg);e!=nil{t.Fatal(e)}}
}
func TestProviderExact(t *testing.T) {
    for _,p:=range []string{"Docker","","podman ","containerd"}{e:=ValidateConfig(Config{p,0,0,true});if e==nil||e.Error()!="provider"{t.Fatal("provider precedence/exactness")}}
}
func TestPortAndTimeout(t *testing.T) {
    for _,p:=range []int{-1,0,65536}{e:=ValidateConfig(Config{"docker",p,0,false});if e==nil||e.Error()!="port"{t.Fatal("bad port")}}
    for _,timeout:=range []int{0,121,-4}{e:=ValidateConfig(Config{"docker",443,timeout,false});if e==nil||e.Error()!="timeout"{t.Fatal("bad timeout")}}
}
func TestRootlessRestriction(t *testing.T) {
    e:=ValidateConfig(Config{"kubernetes",443,20,true});if e==nil||e.Error()!="rootless"{t.Fatal("accepted rootless kubernetes")}
}
