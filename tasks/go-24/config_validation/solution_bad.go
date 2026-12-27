package solution
type Config struct { Provider string; Port, TimeoutSeconds int; Rootless bool }
func ValidateConfig(cfg Config) error {return nil}
