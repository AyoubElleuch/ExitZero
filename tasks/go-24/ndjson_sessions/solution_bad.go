package solution
type Event struct { Session string `json:"session"`; Seq int `json:"seq"`; Text string `json:"text"` }
func DecodeEvents(input string)([]Event,error){return []Event{},nil}
