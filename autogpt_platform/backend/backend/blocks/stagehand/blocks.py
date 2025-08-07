import logging
from typing import Any, Dict, Literal, Optional

from backend.data.block import Block, BlockCategory, BlockOutput, BlockSchema
from backend.data.model import CredentialsField, CredentialsMetaInput, SchemaField

logger = logging.getLogger(__name__)


StagehandCredentials = CredentialsMetaInput[Literal["stagehand"], Literal["api_key"]]  # type: ignore


def StagehandCredentialsField() -> StagehandCredentials:
    return CredentialsField(
        description="Stagehand API credentials",
        provider="stagehand",
    )


class StagehandInitBlock(Block):
    """
    Initializes a Stagehand browser session for automation.
    """

    class Input(BlockSchema):
        browserbase_api_key: str = SchemaField(
            description="Browserbase API key (or use 'LOCAL' for local browser)",
            secret=True,
        )
        model_api_key: str = SchemaField(
            description="API key for the LLM model (e.g., OpenAI API key)",
            secret=True,
        )
        browserbase_project_id: Optional[str] = SchemaField(
            description="Browserbase project ID (required if using Browserbase)",
            default=None,
        )
        model_name: str = SchemaField(
            description="LLM model name (e.g., 'gpt-4o', 'claude-3-5-sonnet')",
            default="gpt-4o",
        )
        env: str = SchemaField(
            description="Environment to use ('BROWSERBASE' or 'LOCAL')",
            default="LOCAL",
        )
        headless: bool = SchemaField(
            description="Run browser in headless mode (only for LOCAL env)",
            default=False,
        )

    class Output(BlockSchema):
        session_id: str = SchemaField(
            description="Unique session ID for this Stagehand instance"
        )
        success: bool = SchemaField(description="Whether initialization was successful")
        error: Optional[str] = SchemaField(
            description="Error message if initialization failed"
        )

    def __init__(self):
        super().__init__(
            id="b685abf9-796b-47f5-b7ac-dcffb70635a3",
            description="Initialize a Stagehand browser automation session",
            categories={BlockCategory.AI, BlockCategory.DEVELOPER_TOOLS},
            input_schema=StagehandInitBlock.Input,
            output_schema=StagehandInitBlock.Output,
            test_input={
                "browserbase_api_key": "LOCAL",
                "model_api_key": "test-api-key",
                "model_name": "gpt-4o",
                "env": "LOCAL",
                "headless": True,
            },
            test_output=[
                ("session_id", "test-session-123"),
                ("success", True),
                ("error", None),
            ],
        )
        self._sessions: Dict[str, Any] = {}

    async def run(self, input_data: Input, **kwargs) -> BlockOutput:
        try:
            import uuid

            from stagehand import Stagehand, StagehandConfig

            # Create unique session ID
            session_id = str(uuid.uuid4())

            # Configure Stagehand
            if input_data.env == "BROWSERBASE":
                config = StagehandConfig(  # type: ignore
                    env="BROWSERBASE",
                    apiKey=input_data.browserbase_api_key,
                    projectId=input_data.browserbase_project_id,
                    modelName=input_data.model_name,
                )
            else:  # LOCAL
                config = StagehandConfig(  # type: ignore
                    env="LOCAL",
                    modelName=input_data.model_name,
                )

            # Create Stagehand instance with model API key
            stagehand = Stagehand(
                config=config,
                model_api_key=input_data.model_api_key,
                use_rich_logging=False,  # Disable rich logging in backend
            )

            # Initialize the browser
            await stagehand.init()

            # Store the session
            self._sessions[session_id] = stagehand

            yield "session_id", session_id
            yield "success", True
            yield "error", None

        except Exception as e:
            logger.error(f"Error initializing Stagehand: {str(e)}")
            yield "session_id", ""
            yield "success", False
            yield "error", str(e)


class StagehandActBlock(Block):
    """
    Performs actions on a web page using natural language instructions.
    """

    class Input(BlockSchema):
        session_id: str = SchemaField(description="Session ID from StagehandInitBlock")
        url: Optional[str] = SchemaField(
            description="URL to navigate to before performing action (optional)",
            default=None,
        )
        instruction: str = SchemaField(
            description="Natural language instruction for the action to perform"
        )
        use_vision: bool = SchemaField(
            description="Use visual AI to identify elements on the page",
            default=False,
        )

    class Output(BlockSchema):
        success: bool = SchemaField(
            description="Whether the action was successfully performed"
        )
        message: str = SchemaField(description="Result message or error description")
        current_url: str = SchemaField(description="Current page URL after action")

    def __init__(self):
        super().__init__(
            id="97881292-a597-4410-a243-a05c6fc1e695",
            description="Perform browser actions using natural language via Stagehand",
            categories={BlockCategory.AI, BlockCategory.DEVELOPER_TOOLS},
            input_schema=StagehandActBlock.Input,
            output_schema=StagehandActBlock.Output,
            test_input={
                "session_id": "test-session-123",
                "url": "https://example.com",
                "instruction": "Click the search button",
                "use_vision": False,
            },
            test_output=[
                ("success", True),
                ("message", "Action completed successfully"),
                ("current_url", "https://example.com"),
            ],
        )

    async def run(self, input_data: Input, **kwargs) -> BlockOutput:
        try:
            # Get the Stagehand instance from the init block
            from backend.blocks.stagehand.blocks import StagehandInitBlock

            init_block = StagehandInitBlock()
            stagehand = init_block._sessions.get(input_data.session_id)

            if not stagehand:
                yield "success", False
                yield "message", f"Session {input_data.session_id} not found. Please initialize first."
                yield "current_url", ""
                return

            page = stagehand.page

            # Navigate to URL if provided
            if input_data.url:
                await page.goto(input_data.url)

            # Perform the action
            await page.act(input_data.instruction, use_vision=input_data.use_vision)

            # Get current URL
            current_url = page.url

            yield "success", True
            yield "message", "Action completed successfully"
            yield "current_url", current_url

        except Exception as e:
            logger.error(f"Error in StagehandActBlock: {str(e)}")
            yield "success", False
            yield "message", f"Error: {str(e)}"
            yield "current_url", ""


class StagehandExtractBlock(Block):
    """
    Extracts structured data from a web page using natural language or schema.
    """

    class Input(BlockSchema):
        session_id: str = SchemaField(description="Session ID from StagehandInitBlock")
        url: Optional[str] = SchemaField(
            description="URL to navigate to before extraction (optional)",
            default=None,
        )
        instruction: str = SchemaField(
            description="Natural language instruction for what to extract"
        )
        extraction_schema: Optional[Dict[str, Any]] = SchemaField(
            description="Optional schema to structure the extracted data",
            default=None,
        )

    class Output(BlockSchema):
        success: bool = SchemaField(description="Whether extraction was successful")
        extracted_data: Any = SchemaField(description="The extracted data")
        error: Optional[str] = SchemaField(
            description="Error message if extraction failed"
        )

    def __init__(self):
        super().__init__(
            id="14aa8191-05a4-4bc6-aed6-2bf442796caa",
            description="Extract data from web pages using Stagehand",
            categories={
                BlockCategory.AI,
                BlockCategory.DEVELOPER_TOOLS,
                BlockCategory.SEARCH,
            },
            input_schema=StagehandExtractBlock.Input,
            output_schema=StagehandExtractBlock.Output,
            test_input={
                "session_id": "test-session-123",
                "url": "https://example.com",
                "instruction": "Extract all product prices",
                "extraction_schema": None,
            },
            test_output=[
                ("success", True),
                ("extracted_data", ["$19.99", "$29.99", "$39.99"]),
                ("error", None),
            ],
        )

    async def run(self, input_data: Input, **kwargs) -> BlockOutput:
        try:
            # Get the Stagehand instance from the init block
            from backend.blocks.stagehand.blocks import StagehandInitBlock

            init_block = StagehandInitBlock()
            stagehand = init_block._sessions.get(input_data.session_id)

            if not stagehand:
                yield "success", False
                yield "extracted_data", None
                yield "error", f"Session {input_data.session_id} not found. Please initialize first."
                return

            page = stagehand.page

            # Navigate to URL if provided
            if input_data.url:
                await page.goto(input_data.url)

            # Extract data
            if input_data.extraction_schema:
                result = await page.extract(
                    instruction=input_data.instruction,
                    schema=input_data.extraction_schema,
                )
            else:
                result = await page.extract(input_data.instruction)

            yield "success", True
            yield "extracted_data", result
            yield "error", None

        except Exception as e:
            logger.error(f"Error in StagehandExtractBlock: {str(e)}")
            yield "success", False
            yield "extracted_data", None
            yield "error", str(e)


class StagehandObserveBlock(Block):
    """
    Observes and plans an action before executing it.
    """

    class Input(BlockSchema):
        session_id: str = SchemaField(description="Session ID from StagehandInitBlock")
        url: Optional[str] = SchemaField(
            description="URL to navigate to before observing (optional)",
            default=None,
        )
        instruction: str = SchemaField(
            description="Natural language instruction to observe/plan"
        )
        use_vision: bool = SchemaField(
            description="Use visual AI to identify elements",
            default=False,
        )

    class Output(BlockSchema):
        success: bool = SchemaField(description="Whether observation was successful")
        action_plan: str = SchemaField(description="Description of the planned action")
        selectors: list[str] = SchemaField(
            description="CSS selectors identified for the action"
        )
        error: Optional[str] = SchemaField(
            description="Error message if observation failed"
        )

    def __init__(self):
        super().__init__(
            id="101bb67c-333e-4f73-8cbc-eff62ff8e7e4",
            description="Observe and plan browser actions using Stagehand",
            categories={BlockCategory.AI, BlockCategory.DEVELOPER_TOOLS},
            input_schema=StagehandObserveBlock.Input,
            output_schema=StagehandObserveBlock.Output,
            test_input={
                "session_id": "test-session-123",
                "url": "https://example.com",
                "instruction": "Click the login button",
                "use_vision": False,
            },
            test_output=[
                ("success", True),
                ("action_plan", "Click on the login button element"),
                ("selectors", ["#login-btn", ".login-button"]),
                ("error", None),
            ],
        )

    async def run(self, input_data: Input, **kwargs) -> BlockOutput:
        try:
            # Get the Stagehand instance from the init block
            from backend.blocks.stagehand.blocks import StagehandInitBlock

            init_block = StagehandInitBlock()
            stagehand = init_block._sessions.get(input_data.session_id)

            if not stagehand:
                yield "success", False
                yield "action_plan", ""
                yield "selectors", []
                yield "error", f"Session {input_data.session_id} not found. Please initialize first."
                return

            page = stagehand.page

            # Navigate to URL if provided
            if input_data.url:
                await page.goto(input_data.url)

            # Observe the action
            observations = await page.observe(
                input_data.instruction, use_vision=input_data.use_vision
            )

            # Extract selectors and action plan from observations
            selectors = []
            action_plan = input_data.instruction

            if observations:
                if isinstance(observations, list):
                    for obs in observations:
                        if hasattr(obs, "selector"):
                            selectors.append(obs.selector)
                    action_plan = f"Will perform: {input_data.instruction}"
                else:
                    action_plan = str(observations)

            yield "success", True
            yield "action_plan", action_plan
            yield "selectors", selectors
            yield "error", None

        except Exception as e:
            logger.error(f"Error in StagehandObserveBlock: {str(e)}")
            yield "success", False
            yield "action_plan", ""
            yield "selectors", []
            yield "error", str(e)


class StagehandCloseBlock(Block):
    """
    Closes a Stagehand browser session.
    """

    class Input(BlockSchema):
        session_id: str = SchemaField(description="Session ID to close")

    class Output(BlockSchema):
        success: bool = SchemaField(description="Whether the session was closed")
        message: str = SchemaField(description="Status message")

    def __init__(self):
        super().__init__(
            id="33fc55c8-7c2a-43f6-8d33-82d67d4546ce",
            description="Close a Stagehand browser session",
            categories={BlockCategory.DEVELOPER_TOOLS},
            input_schema=StagehandCloseBlock.Input,
            output_schema=StagehandCloseBlock.Output,
            test_input={
                "session_id": "test-session-123",
            },
            test_output=[
                ("success", True),
                ("message", "Session closed successfully"),
            ],
        )

    async def run(self, input_data: Input, **kwargs) -> BlockOutput:
        try:
            # Get the Stagehand instance from the init block
            from backend.blocks.stagehand.blocks import StagehandInitBlock

            init_block = StagehandInitBlock()
            stagehand = init_block._sessions.get(input_data.session_id)

            if not stagehand:
                yield "success", False
                yield "message", f"Session {input_data.session_id} not found"
                return

            # Close the browser
            await stagehand.close()

            # Remove from sessions
            del init_block._sessions[input_data.session_id]

            yield "success", True
            yield "message", "Session closed successfully"

        except Exception as e:
            logger.error(f"Error closing Stagehand session: {str(e)}")
            yield "success", False
            yield "message", f"Error: {str(e)}"
