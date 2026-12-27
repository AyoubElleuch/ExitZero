package solution
import ("encoding/json";"strings";"errors")
type Event struct { Session string `json:"session"`; Seq int `json:"seq"`; Text string `json:"text"` }
func DecodeEvents(input string)([]Event,error) {
    out:=[]Event{};last:=map[string]int{}
    for _,line:=range strings.Split(input,"\n") {if strings.TrimSpace(line)==""{continue};var wire struct{Session string `json:"session"`; Seq int `json:"seq"`; Text json.RawMessage `json:"text"`}
    if err:=json.Unmarshal([]byte(line),&wire);err!=nil{return nil,err}
    e:=Event{Session:wire.Session,Seq:wire.Seq}
    if wire.Text!=nil {if string(wire.Text)=="null"{return nil,errors.New("invalid text")};if err:=json.Unmarshal(wire.Text,&e.Text);err!=nil{return nil,err}}
    if e.Session==""||e.Seq<=0||last[e.Session]>=e.Seq{return nil,errors.New("invalid sequence")};last[e.Session]=e.Seq;out=append(out,e)}
    return out,nil
}
