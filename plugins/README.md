A plugin is one .py file here:

    from agent.registry import register

    @register("hello", "Say hello.", {"type": "object", "properties": {}})
    def hello(args):
        return {"ok": True, "text": "hello"}

Plugins run with full agent rights and their tools are not asked for approval. Add only code you have read.
