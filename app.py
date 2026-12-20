import io
import os
import re
import sys
import json
import time
import hmac
import calendar
import hashlib

from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from urllib.parse import urlparse, quote
from zoneinfo import ZoneInfo

import requests
import feedparser
import streamlit as st
import pandas as pd
import plotly.express as px
import psycopg

from psycopg.rows import dict_row
from bs4 import BeautifulSoup
from google import genai
from gtts import gTTS


COLLECT_ONLY = "--collect" in sys.argv
IST = ZoneInfo("Asia/Kolkata")
