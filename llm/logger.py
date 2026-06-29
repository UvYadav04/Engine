from autogen_ext.models.openai import OpenAIChatCompletionClient

class LoggingModel(OpenAIChatCompletionClient):

    async def create(self, messages, **kwargs):

        print("\n" + "="*80)
        print("LLM INPUT")
        print("="*80)

        for i, msg in enumerate(messages):
            print(f"\n[{i}] {type(msg).__name__}")
            print(msg)
        print("\n" + "INPUT END" + "="*80)
        print("\n")

        result = await super().create(messages, **kwargs)

        print("\n" + "="*80)
        print("LLM OUTPUT")
        print("="*80)
        print(result)
        print("\n" + "OUTPUT END" + "="*80 + "\n")

        return result   