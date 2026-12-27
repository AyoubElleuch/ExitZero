package solution
import "testing"
func TestInterleave(t *testing.T) {
    out,e:=DecodeEvents("{\"session\":\"a\",\"seq\":1,\"text\":\"one\"}\n{\"session\":\"b\",\"seq\":1}\n{\"session\":\"a\",\"seq\":3,\"extra\":true}\n")
    if e!=nil||len(out)!=3||out[0].Text!="one"||out[1].Session!="b"||out[2].Seq!=3{t.Fatal(out,e)}
}
func TestSequence(t *testing.T) {
    for _,s:=range []string{"2","1"}{out,e:=DecodeEvents("{\"session\":\"a\",\"seq\":2}\n{\"session\":\"a\",\"seq\":"+s+"}");if out!=nil||e==nil{t.Fatal("sequence accepted")}}
}
func TestMalformedAndInvalid(t *testing.T) {
    for _,s:=range []string{"not json","[]","null","{\"seq\":1}","{\"session\":\"a\",\"seq\":0}","{\"session\":\"b\",\"seq\":1.5}","{\"session\":\"b\",\"seq\":1,\"text\":null}","{\"session\":\"b\",\"seq\":1,\"text\":3}"} {out,e:=DecodeEvents("{\"session\":\"a\",\"seq\":1}\n"+s);if out!=nil||e==nil{t.Fatal("invalid line accepted",s)}}
}
func TestBlankAndEscapedText(t *testing.T) {
    out,e:=DecodeEvents(" \t\r\n\n");if e!=nil||out==nil||len(out)!=0{t.Fatal("empty",out,e)}
    out,e=DecodeEvents("{\"session\":\"b\",\"seq\":7,\"text\":\"a\\nb\"}\r\n");if e!=nil||len(out)!=1||out[0].Text!="a\nb"{t.Fatal(out,e)}
}
