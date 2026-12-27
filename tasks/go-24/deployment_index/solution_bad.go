package solution
type Deployment struct { Provider, DeploymentID, Path string }
type DeploymentKey struct { Provider, DeploymentID string }
func IndexDeployments(records []Deployment) (map[DeploymentKey]string,error) { return map[DeploymentKey]string{},nil }
