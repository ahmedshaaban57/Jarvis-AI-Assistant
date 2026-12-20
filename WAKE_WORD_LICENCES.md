# Wake-word engines and model licences

Jarvis keeps openWakeWord as its default. Its code is Apache 2.0. Its bundled pretrained models, including the default wake phrase, use CC BY-NC-SA 4.0. Check the model terms before redistributing it or using it commercially. [openWakeWord licence notes](https://github.com/dscripka/openWakeWord#license)

The optional sherpa-onnx engine uses the Apache 2.0 code. Check the licence of the specific keyword model you select. [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)

Set `wake_backend` to `sherpa-onnx` in Jarvis settings after placing the local model under `models/sherpa-kws`. The folder needs one encoder, one decoder, one joiner, `tokens.txt` and a tokenized `keywords.txt` for your wake phrase. Jarvis keeps using openWakeWord when the optional engine cannot load. [Keyword spotter example](https://github.com/k2-fsa/sherpa-onnx/blob/master/python-api-examples/keyword-spotter.py)

Set `speech_backend` to `whisper.cpp` to try the optional CPU speech recognizer. Set `whisper_cpp_cli` and `whisper_cpp_model` to the local executable and model paths. Faster-Whisper is the default and the fallback. [whisper.cpp CLI](https://github.com/ggml-org/whisper.cpp/tree/master/examples/cli)
