package solution
import ("testing";"context";"errors")
func TestSuccessSequence(t *testing.T) {
    type key struct{};ctx:=context.WithValue(context.Background(),key{},"v");order:=0
    n,e:=RunSteps(ctx,[]func(context.Context)error{func(c context.Context)error{if c!=ctx||c.Value(key{})!="v"{t.Fatal("wrong context")};order++;return nil},func(c context.Context)error{if order!=1{t.Fatal("wrong order")};order++;return nil}})
    if n!=2||e!=nil||order!=2{t.Fatal(n,e,order)}
}
func TestCancelledBefore(t *testing.T) {
    c,cancel:=context.WithCancel(context.Background());cancel()
    n,e:=RunSteps(c,[]func(context.Context)error{func(context.Context)error{t.Fatal("ran cancelled step");return nil}})
    if n!=0||!errors.Is(e,context.Canceled){t.Fatal(n,e)}
    n,e=RunSteps(c,nil);if n!=0||!errors.Is(e,context.Canceled){t.Fatal("empty cancelled run",n,e)}
}
func TestCancelAfterSuccess(t *testing.T) {
    c,cancel:=context.WithCancel(context.Background());defer cancel()
    n,e:=RunSteps(c,[]func(context.Context)error{func(context.Context)error{cancel();return nil},func(context.Context)error{t.Fatal("second step ran");return nil}})
    if n!=1||!errors.Is(e,context.Canceled){t.Fatal(n,e)}
}
func TestErrorPrecedence(t *testing.T) {
    c,cancel:=context.WithCancel(context.Background());defer cancel();want:=errors.New("step failure")
    n,e:=RunSteps(c,[]func(context.Context)error{func(context.Context)error{return nil},func(context.Context)error{cancel();return want},func(context.Context)error{t.Fatal("third step ran");return nil}})
    if n!=1||e!=want{t.Fatal(n,e)}
}
