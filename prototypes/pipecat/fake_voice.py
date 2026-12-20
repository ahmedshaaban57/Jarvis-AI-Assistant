"""Local Pipecat frames with synthetic input and a fake speaker queue."""

import asyncio

from pipecat.frames.frames import (
    InputAudioRawFrame, InterruptionFrame, LLMTextFrame, TTSAudioRawFrame, TranscriptionFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineWorker
from pipecat.processors.frame_processor import FrameProcessor
from pipecat.workers.runner import WorkerRunner


class FakeStage(FrameProcessor):
    def __init__(self, transform):
        super().__init__()
        self.transform = transform

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        outgoing = self.transform(frame)
        if outgoing is not None:
            await self.push_frame(outgoing, direction)


def vad(frame):
    if isinstance(frame, InputAudioRawFrame) and not any(frame.audio):
        return None
    return frame


def stt(frame):
    if isinstance(frame, InputAudioRawFrame):
        sample = int.from_bytes(frame.audio[:2], "little", signed=True)
        return TranscriptionFrame({1: "initial question", 2: "new question"}[sample],
                                  "fixture", "0", finalized=True)
    return frame


def llm(frame):
    if isinstance(frame, TranscriptionFrame):
        return LLMTextFrame("Answer to " + frame.text)
    return frame


def tts(frame):
    if isinstance(frame, LLMTextFrame):
        # A tag for the fake speaker, with no real synthesis.
        return TTSAudioRawFrame(frame.text.encode(), 16000, 1)
    return frame


async def main():
    queued = []
    audio_ready = asyncio.Event()
    stopped = asyncio.Event()

    def speaker(frame):
        if isinstance(frame, TTSAudioRawFrame):
            queued.append(frame.audio.decode())
            audio_ready.set()
        elif isinstance(frame, InterruptionFrame):
            queued.clear()
            stopped.set()
        return frame

    worker = PipelineWorker(Pipeline([FakeStage(stage) for stage in (vad, stt, llm, tts, speaker)]),
                            enable_rtvi=False, enable_turn_tracking=False)
    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)

    async def exercise():
        await worker.queue_frame(InputAudioRawFrame(bytes(320), 16000, 1))
        await worker.queue_frame(InputAudioRawFrame(b"\x01\x00" * 160, 16000, 1))
        await audio_ready.wait()
        assert queued == ["Answer to initial question"], queued
        audio_ready.clear()
        await worker.queue_frame(InterruptionFrame())
        await stopped.wait()
        assert queued == [], queued
        await worker.queue_frame(InputAudioRawFrame(b"\x02\x00" * 160, 16000, 1))
        await audio_ready.wait()
        assert queued == ["Answer to new question"], queued
        await worker.stop_when_done()

    await asyncio.wait_for(asyncio.gather(runner.run(), exercise()), timeout=10)
    print("Two synthetic turns passed. Interruption cleared the earlier fake speaker queue.")


if __name__ == "__main__":
    asyncio.run(main())
