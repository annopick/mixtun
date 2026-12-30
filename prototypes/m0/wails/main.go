package main

import (
	"context"
	"embed"
	"fmt"
	"log"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/wailsapp/wails/v2"
	"github.com/wailsapp/wails/v2/pkg/options"
	"github.com/wailsapp/wails/v2/pkg/options/assetserver"
	"github.com/wailsapp/wails/v2/pkg/runtime"
)

//go:embed dist
var assets embed.FS

type Probe struct {
	smoke    bool
	sampleHz int
	mode     string
}

func (p *Probe) SampleHz() int      { return p.sampleHz }
func (p *Probe) Smoke() bool        { return p.smoke }
func (p *Probe) Record(line string) { fmt.Println(line) }

func main() {
	p := &Probe{}
	if len(os.Args) == 2 {
		arg := os.Args[1]
		switch {
		case arg == "--smoke":
			p.smoke = true
		case arg == "--run165":
			p.sampleHz = 165
		case strings.HasPrefix(arg, "--sample-hz="):
			hz, err := strconv.Atoi(strings.TrimPrefix(arg, "--sample-hz="))
			if err != nil || (hz != 60 && hz != 120 && hz != 144 && hz != 165) {
				log.Fatal("invalid sample refresh rate")
			}
			p.sampleHz = hz
		case arg == "--power-static":
			p.mode = "static"
		case arg == "--power-minimized":
			p.mode = "minimized"
		default:
			log.Fatal("unknown probe option")
		}
	}
	err := wails.Run(&options.App{
		Title: "mixtun M0 · WebView", Width: 760, Height: 620,
		AssetServer: &assetserver.Options{Assets: assets},
		Bind:        []interface{}{p},
		OnShutdown: func(context.Context) {
			fmt.Printf(`{"event":"quit","at":"%s"}`+"\n", time.Now().UTC().Format(time.RFC3339Nano))
		},
		OnStartup: func(ctx context.Context) {
			if p.sampleHz > 0 {
				time.AfterFunc(66*time.Second, func() { runtime.Quit(ctx) })
			} else if p.mode != "" {
				if p.mode == "minimized" {
					time.AfterFunc(3*time.Second, func() { runtime.WindowMinimise(ctx) })
				}
				time.AfterFunc(70*time.Second, func() { runtime.Quit(ctx) })
			} else if p.smoke {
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
