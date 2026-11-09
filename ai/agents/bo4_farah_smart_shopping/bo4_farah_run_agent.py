"""Independent CLI. Simulation is technical and never real ML inference."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--request', type=Path, help='Explicit BO4 structured request JSON')
    parser.add_argument('--wardrobe', type=Path, help='Explicit BO4 user-ID keyed local wardrobe JSON')
    parser.add_argument('--simulation', action='store_true', help='Synthetic technical tool-calling demonstration')
    parser.add_argument('--provider', choices=['none', 'groq'], default='none', help='Explicit cloud provider activation')
    parser.add_argument('--check-config', action='store_true', help='Validate Groq config without network')
    args = parser.parse_args()
    from .bo4_farah_agent import BO4FarahAgent
    from .bo4_farah_schemas import ShoppingRequest
    from .bo4_farah_wardrobe_tool import LocalWardrobeProvider
    from .data.bo4_farah_polyvore_parquet_inspector import _local
    model = None
    if args.check_config:
        if args.provider != 'groq' or args.simulation:
            parser.error('--check-config requires --provider groq without simulation')
        from .bo4_farah_groq_client import load_groq_settings, GroqConfigurationError
        try:
            settings = load_groq_settings()
        except GroqConfigurationError as error:
            parser.exit(2, 'BO4 Groq configuration error: '+str(error)+'\n')
        print(json.dumps({'configuration_valid': True, 'api_key_configured': True,
                          'model': settings.model if settings.model in ('openai/gpt-oss-120b','openai/gpt-oss-20b') else 'other_configured_model',
                          'temperature': settings.temperature, 'timeout': settings.timeout,
                          'max_retries': settings.max_retries, 'network_called': False}))
        return
    if args.simulation:
        if args.provider != 'none' or args.wardrobe:
            parser.error('Simulation cannot use Groq or a real wardrobe')
        from langchain_core.messages import AIMessage
        class TechnicalModel:
            def bind_tools(self, tools):
                return self
            def invoke(self, messages):
                if len(messages) == 2:
                    return AIMessage(content='', tool_calls=[{'name': 'bo4_farah_budget', 'args': {}, 'id': 'synthetic-call'}])
                return AIMessage(content='Technical simulation completed.')
        model = TechnicalModel()
        if args.request:
            parser.error('Simulation accepts only the built-in synthetic request')
        request = ShoppingRequest.model_validate({'user_id': 'synthetic-user', 'product': {
            'product_id': 'synthetic-product', 'price': '20', 'currency': 'TND'},
            'budget': {'budget': '10', 'currency': 'TND'}})
    else:
        if not args.request:
            parser.error('--request is required outside simulation')
        request = ShoppingRequest.model_validate_json(_local(args.request).read_text(encoding='utf-8'))
        if args.provider == 'groq':
            from .bo4_farah_groq_client import load_groq_settings, create_groq_model, GroqConfigurationError
            try:
                model = create_groq_model(load_groq_settings())
            except GroqConfigurationError as error:
                parser.exit(2, 'BO4 Groq configuration error: '+str(error)+'\n')
    provider = None if args.wardrobe is None else LocalWardrobeProvider(args.wardrobe)
    result = BO4FarahAgent(model=model, wardrobe_provider=provider).run(request)
    result['mode'] = 'synthetic_technical_simulation' if args.simulation else ('groq' if args.provider == 'groq' else 'no_llm_configured')
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
