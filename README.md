# Basic Gemini API Wrapper

## Installation

```
pip install "git+https://github.com/hecker5556/geminiai"
```

## Usage

### Python
```py
from geminiai import GeminiAI, Tools
import asyncio

async def main():
    async with GeminiAI(apikey=apikey) as gemini:
        # List models
        models = await gemini.list_models()
        # List voices
        voices = await gemini.list_voices()

        # Example query
        response = await gemini.generate_content(query="Hello", model="gemini-flash-latest")

        # Providing a file
        files = []
        files.append(
            gemini.File(file_path="image.png", mime_type="image/png", file_type="image")
        )
        response = await gemini.generate_content(query="Identify whats in this image", files=files, model="gemini-flash-latest")
        
        # Providing tools
        tools = Tools()
        @tools.tool(description="get weather at location", parameter_descriptions = {"location": "Which city to query"})
        def get_weather(location: str):
            ...
        from search_engines import Search_Engines
        sg = Search_Engines()
        tools.tool(func=sg.search)
        response = await gemini.generate_content(query="Whats the weather like in New York?", model="gemini-flash-latest", tools=tools)

        # Continuing a conversation
        previous_interaction_id = response['id']
        response = await gemini.generate_content(query="Wait, what did I just ask you?", previous_interaction_id = previous_interaction_id, model="gemini-flash-latest")

        # Access object history
        print(gemini.history)

        # Use object history (stateless)
        response = await gemini.generate_content(query="What were we talking about?", store=False, history=gemini.history)
```

### Features
* Handles async/sync function_calls (`Tools`)
* HTTPS requests made with aiohttp, ability to use proxy with it
* Uploads files or passes them inline
* Retries if model is unavailable
* Uses new interactions endpoint
* Settings for speech and questions in class format