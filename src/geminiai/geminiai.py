import aiohttp
import asyncio
from aiohttp_socks import ProxyConnector
import json
import functools
import inspect
from typing import Callable, get_type_hints, Literal, get_args, get_origin, Literal, NotRequired, TypedDict, Unpack
import re
import os
import mimetypes
import logging
import base64

logger = logging.getLogger(__name__)
logger.addHandler(logging.NullHandler())

class Tools:
    def __init__(self):
        self.functions = {}
    def _name_property(self, info):
        type_name: str = info.get("type")
        items_type = None
        if type_name.startswith("list"):
            items_type = re.search(r"list\[(.*?)\]", type_name).group(1)
        elif type_name.startswith("Literal"):
            result = {
                "type": "string",
                "enum": info.get("literal_values"),
            }
            if info.get("description"):
                result.update({"description": info.get("description")})
            return result
        replacements = {
            "bool": "boolean",
            "str": "string",
            "int": "integer",
            "list": "array"
        }
        for k, v in replacements.items():
            type_name = type_name.replace(k, v)
            if items_type:
                items_type = items_type.replace(k, v)
        result =  {
            "type": type_name
        }
        if items_type:
            result.update({
                "items": items_type
            })
        if info.get("description"):
            result.update({
                "description": info.get("description")
            })
        return result
    def prepare_tools(self):
        tools_array = []
        for name, func in self.functions.items():
            tools_array.append(
                {
                    "type": "function",
                    "name": func.get("name"),
                    "description": func.get("description"),
                    "parameters": {
                        "type": "object",
                        "properties": {
                            name: self._name_property(info)
                            for name, info in func.get("parameters").items()
                        },
                        "required": [
                            name for name, info in func.get("parameters").items() if info.get("required") == True
                        ]
                    }
                }
            )
        return tools_array
    def tool(self, func: Callable | None = None, *, function_name: str = None, description: str = None, parameter_descriptions: dict[str, str] = None):
        def decorator(fn: Callable) -> Callable:
            sig = inspect.signature(fn)
            type_hints = get_type_hints(fn)
            doc = description if description else inspect.getdoc(fn)
            params_info = {
                name: {
                    "type": getattr(type_hints.get(name, param.annotation), "__name__", str(type_hints.get(name, param.annotation))),
                    "default": None if param.default is inspect.Parameter.empty else param.default,
                    "kind": param.kind.name,
                    "required": True if param.default is inspect.Parameter.empty else False,
                    "description": parameter_descriptions.get(name) if parameter_descriptions is not None else None,
                    "literal_values": list(get_args(type_hints.get(name, param.annotation))) if get_origin(type_hints.get(name, param.annotation)) is Literal else None,
                }
              for name, param in sig.parameters.items() if param.kind.name != "VAR_KEYWORD" and param.kind.name != "VAR_POSITIONAL"
            } 
            return_hint = type_hints.get("return", sig.return_annotation)
            return_type = getattr(return_hint, "__name__", str(return_hint))
            self.functions[function_name if function_name else fn.__name__] = {
                "name": function_name if function_name else fn.__name__,
                "description": doc,
                "parameters": params_info,
                "return_type": return_type,
                "callable": fn,
                "is_async": inspect.iscoroutinefunction(fn),
            }
            if inspect.iscoroutinefunction(fn):
                @functools.wraps(fn)
                async def async_wrapper(*args, **kwargs):
                    bound = sig.bind(*args, **kwargs)
                    bound.apply_defaults()
                    return await fn(*args, **kwargs)
                return async_wrapper
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                sig = inspect.signature(func)
                bound = sig.bind(*args, **kwargs)
                bound.apply_defaults()
                return func(*args, **kwargs)
            return wrapper
        if func is not None:
            return decorator(func)
        return decorator

class ListVoicesParams(TypedDict):
    language_code: NotRequired[list[str]]
    region_code: NotRequired[list[str]]
    accent: NotRequired[list[str]]
    gender: NotRequired[list[str]]
    pitch: NotRequired[list[str]]
    persona: NotRequired[list[str]]
    context: NotRequired[list[str]]
    type_: NotRequired[list[str]]
    search: NotRequired[str]
    page_size: NotRequired[int]
    page_token: NotRequired[str]

class GeminiAI:
    def __init__(self, apikey: str, session: aiohttp.ClientSession = None, proxy: str = None):
        self.session = session
        self.close_session = session is None
        self.proxy = proxy
        self.apikey = apikey
        self.params = {
            "key": self.apikey
        }
        self.history = []
    async def __aenter__(self):
        if self.session is None:
            self.session = aiohttp.ClientSession(
                connector=ProxyConnector.from_url(self.proxy) if self.proxy else aiohttp.TCPConnector()
            )
        return self
    async def __aexit__(self, exc_type, exc, tb):
        if self.close_session:
            await self.session.close()
    async def list_models(self, page_size: int = None, page_token: str = None):
        url = "https://generativelanguage.googleapis.com/v1beta/models"
        params = self.params.copy()
        if page_size is not None:
            params['pageSize'] = page_size
        if page_token is not None:
            params['pageToken'] = page_token
        async with self.session.get(url, params=params, ) as r:
            response = await r.json()
        return response
    async def list_voices(self, **kwargs: Unpack[ListVoicesParams]):
        """
        Args:
            language_code (list[str]): BCP-47 language tag(s) (for example, ["en-US", "en-GB"]). Case-insensitive exact match.
            region_code (list[str]): ISO 3166-1 alpha-2 or UN M.49 region code(s) (for example, ["US", "GB"]).
            accent (list[str]): Regional accent descriptor(s) (for example, ["American", "British"]).
            gender (list[str]): Perceived gender presentation ("female", "male", or "neutral").
            pitch (list[str]): Vocal pitch classification ("low", "medium", or "high").
            persona (list[str]): Vocal persona or character archetype (for example, ["Warm, Friendly"], ["Narrator"]).
            context (list[str]): Optimal usage domain (for example, ["Audiobook", "Conversational", "News"]).
            type_ (list[str]): Filter by voice source: "prebuilt", "prompted" (Voice design and Voice remixing), or "replicated" (Voice replication).
            search (str): Free-text substring search matched case-insensitively against both display_name and description.
            page_size (int): Maximum number of voices returned per page (default 50, maximum 1000).
            page_token (str): Token from response.next_page_token to fetch the next page of results.
        """
        url = "https://generativelanguage.googleapis.com/v1beta/voices"
        params = {**self.params, **{k: v for k, v in kwargs.items() if v is not None}}
        async with self.session.get(url, params=params, ) as r:
            response = await r.json()
        return response
    class generation_config:
        def __init__(self, thinking_level: Literal['minimal', 'low', 'medium', 'high', 'xhigh'] = None, seed: int = None, stop_sequences: list[str] = None, tool_choice: Literal['auto', 'any', 'none', 'validated'] = None,
                     thinking_summaries: Literal['auto', 'none'] = None, max_output_tokens: int = None, video_config = None,
                     transcription_config = None, structured_speech_config = None, ):
            self.config = {
                "thinking_level": thinking_level,
                "seed": seed,
                "stop_sequences": stop_sequences,
                "tool_choice": tool_choice,
                "thinking_summaries": thinking_summaries,
                "max_output_tokens": max_output_tokens,
                "video_config": video_config,
                "transcription_config": transcription_config,
                "structured_speech_config": structured_speech_config
            }
        def make_config(self):
            payload = {}
            for key, value in self.config:
                if value is not None:
                    payload[key] = value
            return payload
    async def upload_file(self, file_path: str):
        mime_type = mimetypes.guess_type(file_path)[0]
        size = os.path.getsize(file_path)
        headers = {
            "x-goog-api-key": self.apikey,
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(size),
            "X-Goog-Upload-Header-Content-Type": mime_type,
            "Content-Type": "application/json"
        }
        data = {
            'file': {
                'display_name': os.path.basename(file_path)
            }
        }
        async with self.session.post('https://generativelanguage.googleapis.com/upload/v1beta/files', headers=headers, json=data) as r:
            upload_url = r.headers.get("x-goog-upload-url")
        headers = {
            'X-Goog-Upload-Offset': '0',
            'X-Goog-Upload-Command': 'upload, finalize',
            'content-length': str(size),
        }
        data = open(file_path, "rb").read()
        async with self.session.post(upload_url, data=data, headers=headers, ) as r:
            response = await r.json()
        return response
    class File:
        class processing:
            def __init__(self):
                self.data = {
                    "type": "static"
                }
                self.page_resolution = None
            def set_page_options(self, start_page: int = None, end_page: int = None, content_layers: list[Literal['page_image', 'page_text']] = None,
                            resolution: Literal['low', 'medium', 'high'] = None):
                self.data['page_options'] = {}
                if start_page:
                    self.data['page_options']['start_page'] = start_page
                if end_page:
                    self.data['page_options']['end_page'] = end_page
                if content_layers:
                    self.data['page_options']['content_layers'] = content_layers
                self.resolution = resolution
            def set_spreadsheet_options(self, sheet_index: int = None, visible_cells: str = None, content_layers: list[Literal['data', 'formulas', 'visual']] = None,
                                        resolution: Literal['low', 'medium', 'high'] = None):
                self.data['spreadsheet_options'] = {}
                if sheet_index:
                    self.data['spreadsheet_options']['sheet_index'] = sheet_index
                if visible_cells:
                    self.data['spreadsheet_options']['visible_cells'] = visible_cells
                if content_layers:
                    self.data['spreadsheet_options']['content_layers'] = content_layers
                self.resolution = resolution
            def get_options(self):
                return self.data
        def __init__(self, mime_type: str, url: str = None, file_path: str = None, file_type: Literal['image', 'video', 'document'] = None):
            self.url = url
            self.file_path = file_path
            self.mime_type = mime_type
            self.file_type = file_type
            self.upload_type = None
            self.processing_options = None
        def set_processing_options(self, options: GeminiAI.File.processing):
            self.processing_options = options
        def make_file(self):
            payload = {
                "uri": None,
                "mime_type": None,
                "type": None,
            }
            if self.processing_options and self.processing_options.resolution is not None:
                payload['resolution'] = self.processing_options.resolution
            if self.processing_options:
                payload['processing'] = self.processing_options.get_options()
            if self.url:
                payload['uri'] = self.url
                payload['mime_type'] = self.mime_type
                payload['type'] = self.file_type if self.file_type else "image" if "image" in self.mime_type else "video" if "video" in self.mime_type else "document"
                self.upload_type = False
            elif self.file_path:
                self.mime_type = mimetypes.guess_type(self.file_path)[0]
                payload['mime_type'] = mimetypes.guess_type(self.file_path)[0]
                payload['type'] = self.file_type if self.file_type else "image" if "image" in self.mime_type else "video" if "video" in self.mime_type else "document"
                payload['uri'] = self.file_path
                self.upload_type = True
            return payload
                
    async def generate_content(self, query: str | list[str], model: str, speech_metadata: GeminiAI.speech_metadata = None, speech_config: GeminiAI.speech_config = None, system_instruction: str = None, tools: Tools = None,
                               generation_conf: GeminiAI.generation_config = None, previous_interaction_id: str = None,
                               files: list[GeminiAI.File] = None, retry_on_unavailable: bool = True, questions: GeminiAI.questions = None,
                               history: list[dict] = None, store: bool = False):
        if self.session is None:
            raise RuntimeError(f"No session present, {type(self).__name__} must be initialized using `async with` or provide a session")
        url = f"https://generativelanguage.googleapis.com/v1beta/interactions"
        if "-tts" in model:
            if speech_config is None:
                raise RuntimeError(f"Provide speech config to use tts model, use `GeminiAI.speech_config()` class.")
            data = {
                "model": model,
                "input": [
                    {
                        "type": "user_input",
                        "content": []
                    }
                ],
                "response_format": {
                    "type": "audio"
                },
                "generation_config": {
                    "speech_config": speech_config.get_config()
                }
            }
            if isinstance(query, list):
                for idx, text in enumerate(query):
                    content_text = {
                        "type": "text",
                        "text": text,
                    }
                    if speech_metadata is not None:
                        content_text['annotations'] = [
                            speech_metadata.get_metadata(idx)
                        ]
                        
                    data['input'][0]['content'].append(
                        content_text
                    )
            else:
                content_text = {
                    "type": "text",
                    "text": query,
                }
                if speech_metadata is not None:
                    content_text['annotations'] = [
                        speech_metadata.get_metadata(0)
                    ]
                    
                data['input'][0]['content'].append(
                    content_text
                )
        else:
            data = {
                "input": query,
                "model": model
            }
            if system_instruction is not None:
                data['system_instruction'] = system_instruction
            if store:
                data['store'] = store
            if files:
                data['input'] = [
                    {"type": "text", "text": query}
                ]
                total_size = sum([os.path.getsize(x.file_path) for x in files if x.file_path is not None])
                to_upload = total_size > 20 * 1024 * 1024
                for file in files:
                    prepared_file = file.make_file()
                    if file.upload_type and to_upload:
                        result = await self.upload_file(file.file_path)
                        prepared_file['uri'] = result['file']['uri']
                    elif file.upload_type:
                        prepared_file['data'] = str(base64.b64encode(open(file.file_path, "rb").read()))
                    data['input'].append(prepared_file)
            if history:
                if isinstance(data['input'], list):
                    data['input'] = history + [{"type": "user_input", "content": data['input']}]
                else:
                    data['input'] = history + [{"type": "user_input", "content": query}]
            if tools is not None:
                data['tools'] = tools.prepare_tools()
            if "decision" in model and questions:
                data['questions'] = questions.get_questions()
            elif "decision" in model and questions is None:
                raise RuntimeError(f"Provide questions to the decisions model, create questions with `GeminiAI.questions()` class")
            if previous_interaction_id:
                data['previous_interaction_id'] = previous_interaction_id
        if generation_conf:
            if data.get("generation_config"):
                data['generation_config'].update(generation_conf.make_config())
            else:
                data['generation_config'] = generation_conf.make_config()

        headers = {
            'x-goog-api-key': self.apikey,
            'content-type': 'application/json'
        }
        logger.debug(f"Sending payload: \n{json.dumps(data, ensure_ascii=False)}")
        response = {}
        async with self.session.post(url, headers=headers, json=data) as r:
            response = await r.json()
        logger.debug(f"Response: \n{json.dumps(response, ensure_ascii=False)}")
        while response.get("error", {}).get("code") == "service_unavailable" and retry_on_unavailable:
            logger.debug(f"{response.get('error', {}).get('code')}: waiting 10 seconds...")
            await asyncio.sleep(10)
            async with self.session.post(url, headers=headers, json=data) as r:
                response = await r.json()
            logger.debug(f"Response: \n{json.dumps(response, ensure_ascii=False)}")
        if response.get("error"):
            return response
        self.history.append({"type": "user_input", "content": data['input'] if isinstance(data['input'], list) else [{'type': 'text', 'text': data['input']}]})
        self.history.extend(response.get('steps', []))
        while response.get("status") == "requires_action":
            logger.debug(f"Model responded with: {response.get('status')}")
            function_response = {
                "model": model,
                "input": [],
                "tools": data['tools'],
            }
            if store != True:
                function_response.update({"previous_interaction_id": response.get("id")})
            for step in response.get("steps", []):
                if step['type'] == 'function_call':
                    logger.debug(f"Model calling a function: `{step['name']}` with arguments: {step['arguments']}")
                    func = tools.functions.get(step['name'])
                    if func is not None:
                        try:
                            if func['is_async']:
                                function_result = await func['callable'](**step['arguments'])
                            else:
                                function_result = await asyncio.to_thread(func['callable'], **step['arguments'])
                        except Exception as e:
                            function_result = f"function error: {e}"
                    else:
                        function_result = "Unknown function name"
                    dumped = None
                    if isinstance(function_result, (list, dict)):
                        dumped = await asyncio.to_thread(json.dumps, function_result, ensure_ascii=False)
                    function_response['input'].append(
                            {"type": "function_result",
                            "name": step['name'],
                            "call_id": step['id'],
                            "result": [{
                                "type": "text",
                                "text": (dumped) if isinstance(function_result, (list, dict)) else str(function_result)}],}
                    )
                    logger.debug(f"Function result: {dumped}")
            if len(function_response['input']) > 0:
                
                async with self.session.post(url, headers=headers, json=function_response) as r:
                    response = await r.json()
                logger.debug(f"Response: \n{json.dumps(response, ensure_ascii=False)}")
                while response.get("error", {}).get("code") == "service_unavailable" and retry_on_unavailable:
                    logger.debug(f"{response.get('error', {}).get('code')}: waiting 10 seconds...")
                    await asyncio.sleep(10)
                    async with self.session.post(url, headers=headers, json=function_response) as r:
                        response = await r.json()
                    logger.debug(f"Response: \n{json.dumps(response, ensure_ascii=False)}")
                if response.get("error"):
                    return response
                if response.get("steps"):
                    self.history.extend(function_response['input'])
                    self.history.extend(response['steps'])
        return response
    class speech_metadata:
        def __init__(self):
            self.data = []
        def add_metadata(self, speaker_name: str, speech_style: str = None):
            data = {
                "type": "speech_metadata",
                "speaker": speaker_name,
            }
            if speech_style:
                data['style'] = speech_style
            self.data.append(data)
        def clear(self):
            self.clear()
        def get_metadata(self, index: int):
            return self.data[index]
    class speech_config:
        def __init__(self):
            self.data = {
                "speakers": []
            }
        def add_speaker(self, voice_id: str, speaker_name: str = None):
            data = {
                "voice": voice_id
            }
            if speaker_name:
                data.update({"speaker": speaker_name,})
            self.data['speakers'].append(data)
        def clear(self):
            self.data['speakers'].clear()
        def get_config(self):
            return self.data
    class questions:
        def __init__(self):
            self.data = {}
        class criteria:
            def __init__(self):
                self.data = {
                }
            def set_descriptions(self, true_description: str, false_description: str):
                if isinstance(self.data, list):
                    self.data = {}
                elif isinstance(self.data, dict) and len(list(self.data.keys())) > 1 and self.data.get("true_description") is None or self.data.get("false_description") is None:
                    self.data.clear()
                self.data['true_description'] = true_description
                self.data['false_description'] = false_description
            def add_choice(self, choice: str, choice_description):
                if isinstance(self.data, list):
                    self.data = {}
                elif isinstance(self.data, dict) and self.data.get("true_description"):
                    self.data.clear()
                self.data[choice] = choice_description
            def add_score_choice(self, score_name: str, score_description: str):
                if isinstance(self.data, dict):
                    self.data = []
                self.data.append(f"{score_name}: {score_description}")
            def get_data(self):
                return self.data
        def add_question(self, question_key: str, question_type: Literal['noun', 'choice', 'score'], 
                         instructions: str, criteria: GeminiAI.questions.criteria = None,):
            data = {
                "type": question_type,
                "instructions": instructions,
            }
            if criteria is not None:
                data['criteria'] = criteria.get_data()
            self.data[question_key] = data
        def get_questions(self):
            return self.data

async def async_main():
    from argparse import ArgumentParser
    from dotenv import load_dotenv
    parser = ArgumentParser()
    parser.add_argument("--model", "-m", help="Model to use")
    parser.add_argument("--api-key", help="API key to use in request")
    parser.add_argument("--path-to-dotenv", help="Path to .env with APIKEY")
    parser.add_argument("--list-models", help="List models", action="store_true")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable debugging verbosity")
    args = parser.parse_args()
    if args.verbose:
        logging.basicConfig(level=logging.DEBUG)
    if args.api_key is None and args.path_to_dotenv is None and os.getenv("APIKEY") is None:
        raise RuntimeError(f"No API key provided")
    if args.path_to_dotenv:
        load_dotenv(args.path_to_dotenv)
    api_key = args.api_key if args.api_key else os.getenv("APIKEY")
    async with GeminiAI(api_key) as gai:
        if args.list_models:
            models = await gai.list_models(page_size=25)
            print(json.dumps(models, indent=4, ensure_ascii=False))
            return
        previous_id = None
        while True:
            task = asyncio.create_task(asyncio.to_thread(input, "query: "))
            try:
                query = await task
            except asyncio.CancelledError:
                return
            response = await gai.generate_content(query, model=args.model, previous_interaction_id=previous_id)
            for step in response['steps']:
                if step.get("content"):
                    print(step['content'][0])
            previous_id = response['id']
def main():
    try:
        asyncio.run(async_main())
    except KeyboardInterrupt:
        exit(0)