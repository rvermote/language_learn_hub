# main.py
import os
import csv
import random
import asyncio
import uuid
import glob
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai import errors
import pygame
import edge_tts

# Load environment variables from .env
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL   = os.getenv("MODEL","gemini-2.5-flash")
VOCAB_FILE = os.getenv("VOCAB_FILE", "word-statuses.csv")
SENTENCES_FILE = os.getenv("SENTENCES_FILE", "sentences.txt")
VOICE_RATE = os.getenv("VOICE_RATE", "0%")
PLAYBACK_VOLUME = float(os.getenv("PLAYBACK_VOLUME", "0.5"))

if not API_KEY:
    raise ValueError("GEMINI_API_KEY is missing. Please set it in the .env file.")

broadcast_formats = [
    "sharing a brief personal anecdote",
    "giving a piece of daily advice to listeners",
    "reading a fictional listener's message",
    "delivering a short, neutral informational update",
    "making a thoughtful observation about modern life",
    "discussing a common daily struggle"
]

host_tones = [
    "warm and empathetic",
    "professional and objective",
    "lighthearted and casual",
    "calm and reflective",
    "upbeat and encouraging"
]

# Initialize the Gemini client
client = genai.Client(api_key=API_KEY)

def load_target_vocab(filepath):
    """Reads the CSV and returns a list of words matching the target level."""
    words = []
    try:
        with open(filepath, mode='r', encoding='utf-8') as file:
            reader = csv.reader(file)
            for row in reader:
                # Filter on "seen" column; ensure the row has at least 2 columns and strip whitespace
                if len(row) >= 2 and row[1].strip() == '1':
                    words.append(row[0].strip())
    except FileNotFoundError:
        print(f"Error: Could not find '{filepath}'. Make sure the file exists.")
        exit(1)
        
    return words

def load_sentences(filepath):
    """Reads a line-separated .txt file and returns a cleaned list of sentences."""
    sentences = []
    try:
        with open(filepath, mode='r', encoding='utf-8') as file:
            for line in file:
                cleaned = line.strip()
                if cleaned:  # skip blank lines
                    sentences.append(cleaned)
    except FileNotFoundError:
        print(f"Error: Could not find '{filepath}'. Make sure the file exists.")
        exit(1)

    return sentences

# Load the filtered vocabulary list
vocab_list = load_target_vocab(VOCAB_FILE)
sentence_list = load_sentences(SENTENCES_FILE)

# Safety check
if not vocab_list:
    print(f"Error: No words found in {VOCAB_FILE}.")
    exit(1)

if not sentence_list:
    print(f"Error: No sentences found in {SENTENCES_FILE}.")
    exit(1)

print(f"Successfully loaded {len(vocab_list)} target words from {VOCAB_FILE}.\n")
print(f"Successfully loaded {len(sentence_list)} sentences from {SENTENCES_FILE}.\n")

# --- HELPER FUNCTIONS ---

def generate_text(prompt, temp, max_retries=5):
    """Handles the API call with exponential backoff for 503 errors."""

    while True:
        try:
            response = client.models.generate_content(
                model=MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=temp)
            )
            response_text = response.text.strip()
            print(f"Playing:\n{response_text}\n")
            return response_text
            
        except errors.APIError as e:
            # Check if the error is a 503 UNAVAILABLE or 429 TOO MANY REQUESTS
            if e.code == 503 or e.code == 500 or e.code == 429:
                print(f"Got (Error {e.code}). Retrying...")
                time.sleep(1)
            else:
                # If it's a different error (like a 400 Bad Request), crash normally
                raise e
                
    return None

async def speak_and_play(text, voice, file_prefix, rate="+0%"):
    """Handles Edge-TTS generation, Pygame loading, and playback waiting."""
    temp_filename = f"{file_prefix}_{uuid.uuid4().hex}.mp3"
    
    # Convert to speech
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(temp_filename)
    
    # Play audio
    pygame.mixer.music.load(temp_filename)
    pygame.mixer.music.play()
    
    # Wait for completion
    while pygame.mixer.music.get_busy():
        await asyncio.sleep(0.1)

def cleanup_old_audio():
    """Sweeps the directory and deletes all temporary audio files."""
    # Find all files starting with kor_ or eng_ and ending in .mp3
    temp_files = glob.glob("kor_*.mp3") + glob.glob("eng_*.mp3")
    
    for filepath in temp_files:
        try:
            os.remove(filepath)
        except OSError:
            # Windows still has it locked; ignore it and catch it on the next loop
            pass

async def play_special_segment():
    """Translation quiz: the listener is asked to translate English sentences into Korean."""

    try:
        # Pick some sentences for this segment
        num_sentences = min(random.randint(3,4), len(sentence_list))
        chosen_sentences = random.sample(sentence_list, num_sentences)

        # Brief spoken intro so the listener knows the format flips
        prompt_intro = (
            f"Act as a Korean radio host. In one or two sentences in Korean, announce a special "
            f"translation challenge segment where listeners will hear an English sentence and should "
            f"try to translate it into Korean themselves before hearing the answer."
            f"Return only exactly this structure. No translations, no markdown, no quotes, no highlights."
        )
        print(f"Generating translation-quiz intro...")
        quiz_intro = generate_text(prompt_intro, temp=0.7)
        await speak_and_play(quiz_intro, "ko-KR-SunHiNeural", "kor", "-15%")
        await asyncio.sleep(1)

        for kor_sentence in chosen_sentences:

            # Translate the Korean sentence into English (this is the PROMPT for the listener)
            prompt_en = (
                f"Translate the following Korean sentence into natural English: "
                f"'{kor_sentence}'\n"
                f"Return ONLY the English translation as a single line."
                f"No extra text, no markdown, no quotes, no highlights."
            )
            print(f"Generating English prompt...")
            english_prompt = generate_text(prompt_en, temp=0.3)
            await speak_and_play(english_prompt, "en-US-GuyNeural", "eng", "-25%")

            # Pause so the listener can attempt their own Korean translation
            print(f"Waiting for the listener to translate...\n")
            await asyncio.sleep(22)

            # Speak the Korean sentence as the answer
            print(f"Playing Korean answer: {kor_sentence}...")
            await speak_and_play(kor_sentence, "ko-KR-InJoonNeural", "kor", "-45%")

            await asyncio.sleep(10)

    except Exception as e:
            print(f"An error occurred: {e}")
 
# async def play_special_segment():
#     """Plays a few advertisements using words from the vocab list."""
    
#     try:
#         for ad in range(3):
        
#             target_word_1, target_word_2 = random.sample(vocab_list, 2)
            
#             # Generate sentence
#             prompt_ad = (
#                 f"Use the words '{target_word_1}' and '{target_word_2}' in one or two natural sentences in Korean."
#                 f"Act as if you are an advertiser on a radio channel, advertising your service or product."
#                 f"The structure should be: repeat the used words on the first line, continue with an empty line, then return the sentences."
#                 f"Return only exactly this structure. No translations, no markdown, no quotes, no highlights."
#             )
#             print(f"Generating advertisement for: [{target_word_1}, {target_word_2}]...")
#             advertisement = generate_text(prompt_ad, temp=0.8)
#             await speak_and_play(advertisement, "ko-KR-InJoonNeural", "kor", "-15%")

#             # Pause before the translation
#             print(f"Waiting 10 seconds until translating...\n")
#             await asyncio.sleep(5)
            
#             # Generate translation
#             prompt_en = (
#                 f"Translate the following Korean text into natural English: "
#                 f"'{advertisement}'\n"
#                 f"Return ONLY the English translation."
#                 f"The structure should be: translate the separate words on the first line. continue with an empty line, then return the translated sentence." 
#                 f"Translate the separate words in context of the sentence to avoid translating to the wrong meaning."
#                 f"Return only exactly this structure. No extra text, no markdown, no quotes, no highlights."
#             )
#             print(f"Generating translation...")
#             translation = generate_text(prompt_en, temp=0.3)
#             await speak_and_play(translation, "en-US-GuyNeural", "eng")
            
#             await asyncio.sleep(1)
            
#     except Exception as e:
#             print(f"An error occurred: {e}")


async def generate_and_play():

    print(f"Starting your Language immersion radio at {PLAYBACK_VOLUME * 100}% volume...\n")
    print("Press Ctrl+C to stop.\n")
    
    words_in_current_block = 0
    target_block_length = random.randint(5, 7)
    words_until_special_segment = random.randint(18,22)
    
    current_format = random.choice(broadcast_formats)
    current_tone = random.choice(host_tones)

    pygame.mixer.init()
    pygame.mixer.music.set_volume(PLAYBACK_VOLUME)
    
    try:
        prompt_intro = (
            f"Briefly introduce yourself as a Korean radio host in Korean."
            f"Act as if you are an actual radio host. Use 5-6 sentences."
            f"The introduction should be positive and light-hearted."
            f"In the end, briefly mention we are starting with a section on {current_format}."
            f"Return only exactly this structure. No translations, no markdown, no quotes, no highlights."
        )
        print(f"Generating introduction...")
        intro_text = generate_text(prompt_intro, temp=1)
        await speak_and_play(intro_text, "ko-KR-SunHiNeural", "kor", "-10%")
    except Exception as e:
        print(f"An error occurred: {e}")
    
    while True:

        cleanup_old_audio()
        
        # --- 1. CHECK FOR SPECIAL SEGMENT ---
        if words_until_special_segment <= 0:
            await play_special_segment() # (e.g., The Listener Mail story)
            words_in_current_block = target_block_length # Force main theme switch
            words_until_special_segment = random.randint(18,22) # Reset counter
        
        # --- 2. CHECK FOR THEME SWITCH ---
        if words_in_current_block >= target_block_length:
        
            # Pick new theme
            current_format = random.choice([f for f in broadcast_formats if f != current_format])
            current_tone = random.choice([t for t in host_tones if t != current_tone])
            words_in_current_block = 0
            target_block_length = random.randint(5, 7)
        
            # Announce the transition
            transition_prompt = (
                    f"Act as a Korean radio host." 
                    f"Using one sentence, briefly announce that we are moving on to a new segment about {current_format}."
                    f"Return only exactly this structure. No translations, no markdown, no quotes, no highlights."
                )
            print(f"Generating transition...")
            transition_text = generate_text(transition_prompt, temp=0.6)
            await speak_and_play(transition_text, "ko-KR-SunHiNeural", "kor", "-15%")
            
            await asyncio.sleep(1)
            
        
        # --- 3. NORMAL WORD GENERATION ---
        target_word = random.choice(vocab_list)

        try:
            # Generate sentence
            prompt_kor = (
                f"Use the word '{target_word}' in one natural, intermediate-level (TOPIK 3/4) sentence."
                f"Act as if you are {current_format} using a {current_tone}. Keep the sentence brief."
                f"The structure should be: repeat the used word on the first line, continue with an empty line, then return the sentence."
                f"Return only exactly this structure. No translations, no markdown, no quotes, no highlights."
            )
            print(f"Generating sentence for: [{target_word}]...")
            sentence = generate_text(prompt_kor, temp=0.5)
            await speak_and_play(sentence, "ko-KR-SunHiNeural", "kor", VOICE_RATE)

            # Pause before the translation
            print(f"Waiting until translation...\n")
            await asyncio.sleep(5)

            # Generate translation
            prompt_en = (
                f"Translate the following Korean text into natural English: "
                f"'{sentence}'\n"
                f"Return ONLY the English translation."
                f"The structure should be: translate the separate word on the first line. continue with an empty line, then return the translated sentence." 
                f"Translate the separate word in context of the sentence to avoid translating to the wrong meaning."
                f"Return only exactly this structure. No extra text, no markdown, no quotes, no highlights."
            )
            print(f"Generating translation...")
            translation = generate_text(prompt_en, temp=0.3)
            await speak_and_play(translation, "en-US-AriaNeural", "eng")
                
        except Exception as e:
            print(f"An error occurred: {e}")
        
        words_in_current_block += 1
        words_until_special_segment -= 1
            
        await asyncio.sleep(1)
        
if __name__ == "__main__":
    try:
        asyncio.run(generate_and_play())
    except KeyboardInterrupt:
        print("\nRadio station turned off. See you next time!")