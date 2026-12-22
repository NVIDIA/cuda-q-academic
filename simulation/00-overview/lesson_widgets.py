"""Display the lesson's existing HTML figures; no CUDA-Q import or GPU needed."""
from pathlib import Path
import html
import json

ROOT = Path(__file__).resolve().parent
WIDGETS = {
    "h-pair-updates": ("Parallel amplitude-pair updates", "parallel-amplitude-updates"),
    "workload-comparison": ("Same number of qubits, different workloads", "workload-comparison"),
}
manifest = ROOT / "widgets" / "manifest.json"
if manifest.is_file():
    WIDGETS = {name: (value["title"], value["message_id"])
               for name, value in json.loads(manifest.read_text()).items()}


def widget_html(name):
    title, message_id = WIDGETS[name]
    document = (ROOT / "widgets" / (name + ".html")).read_text()
    # Hosts can attach outputs while they are offscreen. Let the parent request
    # another measurement once the iframe is visible, not just at first load.
    measurement = (
        '<script>(function(){function measure(){var b=document.body,c=getComputedStyle(b);'
        'var h=Math.ceil(b.getBoundingClientRect().height+(parseFloat(c.marginTop)||0)+(parseFloat(c.marginBottom)||0));'
        f'if(h>0)parent.postMessage({{type:"cudaq-widget-height",id:{json.dumps(message_id)},height:h}},"*");'
        '}addEventListener("message",function(e){if(e.source===parent&&e.data&&e.data.type==="cudaq-widget-measure")requestAnimationFrame(measure);});'
        'addEventListener("load",measure);if(window.ResizeObserver)new ResizeObserver(measure).observe(document.body);'
        '})();</script>'
    )
    document = document.replace('</body>', measurement + '</body>')
    frame_id = "lesson-widget-" + name
    navigation = ""
    if name == "gpu-quantum-roles":
        # Keep the sandbox unchanged; accept only this frame's known map target.
        navigation = (
            'if(event.source===frame.contentWindow&&data&&'
            'data.type==="cudaq-widget-navigate"&&data.id==="gpu-quantum-roles"&&'
            'data.target==="simulation-methods"){'
            'var destination=document.getElementById("lesson-widget-simulation-methods");'
            'if(destination){destination.scrollIntoView({block:"start"});'
            'destination.focus({preventScroll:true});}'
            'frame.contentWindow.postMessage({type:"cudaq-widget-navigated",'
            'target:"simulation-methods",found:!!destination},"*");return;}'
        )
    return (
        '<div class="lesson-widget-output">'
        f'<iframe id="{frame_id}" title="{html.escape(title)}" '
        'sandbox="allow-scripts allow-downloads allow-popups allow-popups-to-escape-sandbox" '
        'width="100%" height="1400" style="border:0;display:block;max-width:100%;" '
        f'srcdoc="{html.escape(document, quote=True)}"></iframe></div>\n'
        '<script>(function(){'
        f'var frame=document.getElementById({json.dumps(frame_id)});'
        'if(!frame)return;'
        'var registry=window.__cudaqLessonWidgetListeners||(window.__cudaqLessonWidgetListeners={});'
        'if(registry[frame.id])window.removeEventListener("message",registry[frame.id]);'
        'var listener=function(event){'
        'var data=event.data;'
        + navigation +
        'if(event.source!==frame.contentWindow||!data||data.type!=="cudaq-widget-height"||'
        f'data.id!=={json.dumps(message_id)})return;'
        'if(typeof data.height==="number"&&Number.isFinite(data.height)&&data.height>0)'
        'frame.height=String(Math.max(200,Math.min(12000,Math.ceil(data.height)+2)));'
        '};registry[frame.id]=listener;window.addEventListener("message",listener);'
        'function measure(){frame.contentWindow.postMessage({type:"cudaq-widget-measure"},"*");}'
        'frame.addEventListener("load",measure);'
        'if(window.IntersectionObserver)new IntersectionObserver(function(entries){if(entries.some(function(e){return e.isIntersecting;}))measure();}).observe(frame);'
        'if(window.ResizeObserver)new ResizeObserver(measure).observe(frame);measure();'
        '})();</script>'
    )


def show_widget(name):
    """Run in a notebook display cell. Both widgets execute in the browser."""
    from IPython.display import HTML, display
    display(HTML(widget_html(name)))
