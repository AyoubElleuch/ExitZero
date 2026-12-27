package solution
import "errors"
type Config struct { Provider string; Port, TimeoutSeconds int; Rootless bool }
func ValidateConfig(c Config) error {
    switch {case c.Provider!="docker"&&c.Provider!="podman"&&c.Provider!="kubernetes":return errors.New("provider");case c.Port<1||c.Port>65535:return errors.New("port");case c.TimeoutSeconds<1||c.TimeoutSeconds>120:return errors.New("timeout");case c.Rootless&&c.Provider=="kubernetes":return errors.New("rootless")}
    return nil
}
