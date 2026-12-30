package main

import (
	"context"
	"embed"
	"fmt"
	"log"
	"os"
	"time"

	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"
	"github.com/wailsapp/wails/v2/pkg/runtime"
)

//go:embed dist
var assets embed.FS

type Probe struct{ smoke bool }

func (p *Probe) Smoke() bool        { return p.smoke }
func (p *Probe) Record(line string) { fmt.Println(line) }

func main() {
	p := &Probe{len(os.Args) == 2 && os.Args[1] == "--smoke"}
	err := wails.Run(&options.App{
		Title: "mixtun M0 · WebView", Width: 760, Height: 620,
		AssetServer: &assetserver.Options{Assets: assets},
		Bind:        []interface{}{p},
		OnStartup: func(ctx context.Context) {
			if p.smoke {
				go func() {
					time.Sleep(10 * time.Second)
					runtime.WindowMinimise(ctx)
					time.Sleep(5 * time.Second)
					runtime.WindowUnminimise(ctx)
					time.Sleep(10 * time.Second)
					runtime.Quit(ctx)
				}()
			}
		},
	})
	if err != nil {
		log.Fatal(err)
	}
}
