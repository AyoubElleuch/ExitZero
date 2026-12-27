package solution
type Event struct { ID, Key string; Delta int }
func ApplyEvent(state map[string]int,seen map[string]bool,event Event)(bool,error){return false,nil}
