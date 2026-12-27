package solution
import "testing"
func TestProviderScope(t *testing.T) {
    m,e:=IndexDeployments([]Deployment{{"docker","x","/a"},{"podman","x","/b"}})
    if e!=nil || len(m)!=2 || m[DeploymentKey{"docker","x"}]!="/a" || m[DeploymentKey{"podman","x"}]!="/b" {t.Fatalf("bad scoped index: %v %v",m,e)}
}
func TestDuplicateRejected(t *testing.T) {
    for _,path:=range []string{"/a","/different"} {m,e:=IndexDeployments([]Deployment{{"docker","x","/a"},{"docker","x",path}});if e==nil||m!=nil{t.Fatal("duplicate accepted")}}
}
func TestInvalidAtomic(t *testing.T) {
    for _,r:=range []Deployment{{"","x","/a"},{"docker","","/a"},{"docker","x",""}} {m,e:=IndexDeployments([]Deployment{{"podman","first","/ok"},r});if e==nil||m!=nil{t.Fatal("partial or invalid index returned")}}
}
func TestEmptyAndCase(t *testing.T) {
    m,e:=IndexDeployments(nil); if e!=nil||m==nil||len(m)!=0{t.Fatal("empty result")}
    m,e=IndexDeployments([]Deployment{{"Docker","X","one"},{"docker","X","two"},{"docker","x","three"}})
    if e!=nil||len(m)!=3||m[DeploymentKey{"docker","x"}]!="three"{t.Fatal("case-sensitive keys lost")}
}
