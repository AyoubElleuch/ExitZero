package solution
import "context"
func RunSteps(ctx context.Context, steps []func(context.Context)error)(int,error) {
    if err:=ctx.Err();err!=nil{return 0,err}
    for i,step:=range steps {if err:=ctx.Err();err!=nil{return i,err};if err:=step(ctx);err!=nil{return i,err};if err:=ctx.Err();err!=nil{return i+1,err}}
    return len(steps),nil
}
