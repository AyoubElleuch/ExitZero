package solution
import "errors"
type Event struct { ID, Key string; Delta int }
func ApplyEvent(state map[string]int,seen map[string]bool,event Event)(bool,error){
    if state==nil||seen==nil||event.ID==""||event.Key==""||event.Delta<=0{return false,errors.New("invalid event")}
    if seen[event.ID]{return false,nil}
    state[event.Key]+=event.Delta;seen[event.ID]=true;return true,nil
}
