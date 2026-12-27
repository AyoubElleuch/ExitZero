package solution
import "errors"
type Deployment struct { Provider, DeploymentID, Path string }
type DeploymentKey struct { Provider, DeploymentID string }
func IndexDeployments(records []Deployment) (map[DeploymentKey]string,error) {
    result:=make(map[DeploymentKey]string)
    for _,r:=range records {
        if r.Provider=="" || r.DeploymentID=="" || r.Path=="" { return nil,errors.New("invalid deployment") }
        k:=DeploymentKey{r.Provider,r.DeploymentID}
        if _,ok:=result[k];ok { return nil,errors.New("duplicate deployment") }
        result[k]=r.Path
    }
    return result,nil
}
