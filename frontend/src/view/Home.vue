<script setup>
import { ref, nextTick, onMounted } from 'vue'
import { toast } from 'vue3-toastify'
import 'vue3-toastify/dist/index.css'

// State
const selectedInputType = ref('text')
const inputText = ref('')
const result = ref(null)
const imageFile = ref(null)
const videoFile = ref(null)
const imagePreview = ref(null)
const isDetec = ref(false)
const textInput = ref(null)
const webUrl = ref('')
const videoPreview = ref(null)

// Methods
const handleImageUpload = (e) => {
  const file = e.target.files[0]
  if (file) {
    imageFile.value = file
    imagePreview.value = URL.createObjectURL(file)
    resetResult()
    setTimeout(() => {
      handleDetect()
    }, 500)
  }
}

const handleVideoUpload = (e) => {
  const file = e.target.files[0]
  if (!file) return
  videoFile.value = file
  videoPreview.value = URL.createObjectURL(file)
  resetResult()
  setTimeout(() => {
    handleDetect()
  }, 500)
}

// Reset semua input dan result
const resetAllInputs = () => {
  result.value = null
  inputText.value = ''
  imageFile.value = null
  imagePreview.value = null
  videoFile.value = null
  videoPreview.value = null
  webUrl.value = ''
}

// Reset hanya result saja
const resetResult = () => {
  result.value = null
}

// Ganti input type dengan reset
const changeInputType = (type) => {
  selectedInputType.value = type
  resetResult()
  if (type === 'text') {
    nextTick(() => {
      textInput.value?.focus()
    })
  }
}

// Handle key press untuk Enter
const handleKeyPress = (event) => {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    handleDetect()
  }
}

// Handle key press untuk textarea
const handleTextareaKeyPress = (event) => {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    handleDetect()
  }
}

onMounted(() => {
  if (selectedInputType.value === 'text') {
    focusTextInput()
  }
})

const focusTextInput = () => {
  nextTick(() => {
    textInput.value?.focus()
  })
}

// Fungsi untuk paste URL dari clipboard
const pasteUrl = async () => {
  try {
    const text = await navigator.clipboard.readText()
    if (text) {
      webUrl.value = text
      toast.success('URL berhasil dipaste')
      nextTick(() => {
        const urlInput = document.querySelector('input[type="url"]')
        if (urlInput) {
          urlInput.focus()
        }
      })
    }
  } catch (error) {
    console.error('Gagal paste URL:', error)
    toast.error('Gagal paste URL dari clipboard')
  }
}

// Fetch web content dengan fallback methods
const fetchWebContent = async (url) => {
  try {
    let processedUrl = url.trim()
    if (!processedUrl.startsWith('http://') && !processedUrl.startsWith('https://')) {
      processedUrl = 'https://' + processedUrl
    }
    
    try {
      new URL(processedUrl)
    } catch (e) {
      throw new Error('Format URL tidak valid')
    }

    const methods = [
      {
        name: 'backend-direct',
        fetch: async () => {
          const response = await fetch(`/api/fetch-webpage?url=${encodeURIComponent(processedUrl)}`)
          if (!response.ok) throw new Error(`Backend error: ${response.status}`)
          const data = await response.json()
          if (!data.success) throw new Error(data.error || 'Backend failed')
          return {
            content: data.content,
            finalUrl: processedUrl,
            method: 'backend-direct'
          }
        }
      },
      {
        name: 'textise-api',
        fetch: async () => {
          const textiseUrl = `https://r.jina.ai/${encodeURIComponent(processedUrl)}`
          const response = await fetch(textiseUrl, {
            headers: {
              'Accept': 'text/plain',
              'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
          })
          if (!response.ok) throw new Error('Textise service error')
          const content = await response.text()
          if (!content || content.length < 50) throw new Error('Konten terlalu pendek')
          return {
            content: content,
            finalUrl: processedUrl,
            method: 'textise-api'
          }
        }
      }
    ]
    
    let lastError = null
    for (const method of methods) {
      try {
        console.log(`Mencoba metode: ${method.name}`)
        const result = await Promise.race([
          method.fetch(),
          new Promise((_, reject) => 
            setTimeout(() => reject(new Error('Timeout')), 15000)
          )
        ])
        console.log(`Berhasil dengan metode: ${method.name}`)
        return result
      } catch (error) {
        console.warn(`Metode ${method.name} gagal:`, error.message)
        lastError = error
        await new Promise(resolve => setTimeout(resolve, 1000))
        continue
      }
    }
    
    throw new Error(`Semua metode gagal. Website mungkin memblokir akses otomatis.`)
    
  } catch (error) {
    console.error('Fetch web content error:', error)
    throw error
  }
}

// Fungsi untuk extract text dari HTML
const extractTextFromHTML = (html) => {
  if (!html) return ''
  
  try {
    // Jika konten sudah berupa teks, langsung return
    if (html.length < 1000 || !html.includes('<')) {
      return html
    }
    
    // Cek jika halaman memblokir akses
    const blockedPatterns = [
      /cloudflare/i,
      /captcha/i,
      /enable.?javascript/i,
      /access.?denied/i,
      /security.?check/i
    ]
    
    const isBlocked = blockedPatterns.some(pattern => pattern.test(html))
    
    if (isBlocked) {
      throw new Error('Halaman memblokir akses otomatis')
    }
    
    // Buat DOM parser
    const parser = new DOMParser()
    const doc = parser.parseFromString(html, 'text/html')
    
    // Hapus elemen yang tidak diinginkan
    const unwantedSelectors = [
      'script', 'style', 'nav', 'header', 'footer', 'aside',
      '.navbar', '.header', '.footer', '.sidebar', '.ads',
      '.advertisement', '.ad', '.popup', '.modal',
      'iframe', 'noscript', 'meta', 'link'
    ]
    
    unwantedSelectors.forEach(selector => {
      const elements = doc.querySelectorAll(selector)
      elements.forEach(el => el.remove())
    })
    
    // Ambil konten utama
    let text = ''
    const mainContent = doc.querySelector('main, article, .content, .main, .post-content, #content')
    if (mainContent) {
      text = mainContent.textContent || ''
    } else {
      const body = doc.querySelector('body') || doc.documentElement
      text = body.textContent || ''
    }
    
    // Bersihkan teks
    text = text
      .replace(/\s+/g, ' ')
      .replace(/[\n\r\t]+/g, ' ')
      .replace(/[ ]{2,}/g, ' ')
      .trim()
    
    // Validasi hasil ekstraksi
    if (text.length < 50) {
      throw new Error('Teks yang diekstrak terlalu pendek')
    }
    
    return text
    
  } catch (error) {
    console.error('Error extracting text from HTML:', error)
    throw error
  }
}

// Fungsi validasi URL
const isValidUrl = (string) => {
  try {
    new URL(string)
    return true
  } catch (_) {
    return false
  }
}

// Fungsi untuk mengekstrak kata-kata yang terkait judi
const extractGamblingKeywords = (text) => {
  if (!text || typeof text !== 'string') return []
  
  const gamblingKeywords = [
    'judi online', 'perjudian online', 'judi daring', 'perjudian daring',
    'kasino online', 'casino online', 'taruhan online', 'pertaruhan online',
    'slot online', 'slot88', 'slot gacor', 'slot maxwin',
    'poker online', 'idnpoker', 'idn poker', 'pkv games',
    'dominoqq online', 'domino online', 'bandarq online',
    'togel online', 'toto online', 'lotre online',
    'sbobet', 'maxbet', 'bet365', 'sportsbook online',
    'sabung ayam online', 'sv388', 'deposit judi', 'withdraw judi',
    'bonus new member', 'bonus deposit', 'freebet slot',
    'jackpot slot', 'rtp slot', 'pragmatic play', 'pg soft'
  ]
  
  const foundKeywords = []
  const textLower = text.toLowerCase()
  
  gamblingKeywords.forEach(keyword => {
    const keywordLower = keyword.toLowerCase()
    const regex = new RegExp(`\\b${keywordLower.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\b`, 'gi')
    
    if (regex.test(textLower)) {
      foundKeywords.push(keyword)
    }
  })
  
  return [...new Set(foundKeywords)]
}

// Fungsi untuk mendapatkan teks yang akan dianalisis
const getTextForKeywordAnalysis = () => {
  if (selectedInputType.value === 'text') {
    return inputText.value
  } else if (selectedInputType.value === 'web' && result.value) {
    return result.value.extracted_text || result.value.full_text || ''
  } else if (result.value?.combined_ocr_text) {
    return result.value.combined_ocr_text
  } else if (result.value?.ocr_text) {
    return result.value.ocr_text
  } else if (result.value?.text) {
    return result.value.text
  }
  return ''
}

// Fungsi untuk mendapatkan kata kunci yang terdeteksi
const getDetectedKeywords = () => {
  if (!result.value) return []
  
  if (result.value.gambling_keywords && result.value.gambling_keywords.length > 0) {
    return result.value.gambling_keywords
  }
  
  const analysisText = getTextForKeywordAnalysis()
  if (analysisText) {
    const manualKeywords = extractGamblingKeywords(analysisText)
    if (manualKeywords.length > 0) {
      return manualKeywords
    }
  }
  
  return []
}

// Fungsi untuk highlight kata kunci dalam teks
const highlightKeywordsInText = (text, keywords) => {
  if (!text || !keywords || keywords.length === 0) return text
  
  let highlightedText = text
  keywords.forEach(keyword => {
    const regex = new RegExp(`(${keyword.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi')
    highlightedText = highlightedText.replace(regex, '<mark class="bg-yellow-300 font-bold">$1</mark>')
  })
  
  return highlightedText
}

// Fungsi untuk mendapatkan semua teks OCR dari video
const getAllVideoOcrText = () => {
  if (!result.value || selectedInputType.value !== 'video') return ''
  
  if (result.value.combined_ocr_text && result.value.combined_ocr_text.trim().length > 0) {
    return result.value.combined_ocr_text
  }
  
  if (result.value.ocr_text && result.value.ocr_text.trim().length > 0) {
    return result.value.ocr_text
  }
  
  if (result.value.text && result.value.text.trim().length > 0) {
    return result.value.text
  }
  
  return ''
}

const handleDetect = async () => {
  // Validasi input sebelum proses
  if (selectedInputType.value === 'text' && !inputText.value.trim()) {
    toast.error('Masukkan teks terlebih dahulu')
    return
  } else if (selectedInputType.value === 'image' && !imageFile.value) {
    toast.error('Pilih gambar terlebih dahulu')
    return
  } else if (selectedInputType.value === 'video' && !videoFile.value) {
    toast.error('Pilih video terlebih dahulu')
    return
  } else if (selectedInputType.value === 'web' && !webUrl.value.trim()) {
    toast.error('Masukkan URL web terlebih dahulu')
    return
  } else if (selectedInputType.value === 'web' && !isValidUrl(webUrl.value)) {
    toast.error('Format URL tidak valid. Contoh: https://example.com')
    return
  }

  const toastLoading = toast.loading('Memproses...')
  result.value = null
  isDetec.value = true

  try {
    if (selectedInputType.value === 'text') {
      const res = await fetch('/api/detect-text', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: inputText.value }),
      })

      if (!res.ok) {
        throw new Error('Gagal melakukan deteksi teks')
      }

      result.value = await res.json()

    } else if (selectedInputType.value === 'image') {
      const formData = new FormData()
      formData.append('image', imageFile.value)

      const res = await fetch('/api/detect-image', {
        method: 'POST',
        body: formData,
      })

      if (!res.ok) {
        throw new Error('Gagal melakukan deteksi gambar')
      }

      result.value = await res.json()

    } else if (selectedInputType.value === 'video') {
      const formData = new FormData()
      formData.append('video', videoFile.value)

      toast.info('Memproses video... Ini mungkin memerlukan waktu beberapa saat.')

      const res = await fetch('/api/detect-video', {
        method: 'POST',
        body: formData,
      })

      if (!res.ok) {
        throw new Error('Gagal melakukan deteksi video')
      }

      result.value = await res.json()

    } else if (selectedInputType.value === 'web') {
      toast.info('Mengambil konten web...')
      
      const webContent = await fetchWebContent(webUrl.value)
      console.log(`Berhasil mengambil konten dengan metode: ${webContent.method}`)
      
      const extractedText = extractTextFromHTML(webContent.content)
      console.log(`Berhasil mengekstrak teks, panjang: ${extractedText.length}`)

      toast.info('Menganalisis konten...')
      const res = await fetch('/api/detect-text', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: extractedText }),
      })

      if (!res.ok) {
        throw new Error('Gagal melakukan analisis teks')
      }

      const detectionResult = await res.json()
      
      result.value = {
        ...detectionResult,
        extracted_text: extractedText.substring(0, 2000) + (extractedText.length > 2000 ? '...' : ''),
        source_url: webContent.finalUrl,
        full_text_length: extractedText.length,
        method_used: webContent.method
      }
    }

  } catch (error) {
    console.error('Detection error:', error)
    toast.error(`Error: ${error.message}`)
  } finally {
    isDetec.value = false
    toast.remove(toastLoading)
    if (result.value) {
      toast.success('Deteksi Selesai')
    }
  }
}
</script>

<template>
  <div class="min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100 py-8 px-4">
    <div class="max-w-6xl mx-auto">
      <!-- Header -->
      <div class="text-center mb-12">
        <h1 class="text-4xl font-bold text-gray-800 mb-4">Deteksi Konten Judi Online</h1>
        <p class="text-lg text-gray-600 max-w-2xl mx-auto">
          Deteksi konten judi online dari teks, gambar, video, atau website dengan teknologi AI
        </p>
      </div>

      <!-- Container Input -->
      <div class="grid gap-8 px-8 py-8 mb-8 rounded-3xl bg-gradient-to-br from-blue-100 via-blue-75 to-blue-50 shadow-2xl border-2 border-blue-200">
        <div class="text-2xl font-bold text-slate-800 text-center">Pilih Jenis Input</div>
        
        <!-- Tab Buttons -->
        <div class="flex flex-wrap justify-center font-semibold gap-2">
          <button
            class="px-6 py-3 rounded-lg border-2 border-blue-400 transition-all duration-300 font-bold"
            :class="selectedInputType === 'text' 
              ? 'bg-gradient-to-r from-blue-600 to-blue-700 text-white shadow-2xl' 
              : 'bg-gradient-to-br from-blue-100 to-blue-200 text-blue-800 hover:from-blue-200 hover:to-blue-300 border-blue-400 shadow-lg'"
            @click="changeInputType('text')"
          >
            📝 Teks
          </button>
          <button
            class="px-6 py-3 rounded-lg border-2 border-blue-400 transition-all duration-300 font-bold"
            :class="selectedInputType === 'image' 
              ? 'bg-gradient-to-r from-blue-600 to-blue-700 text-white shadow-2xl' 
              : 'bg-gradient-to-br from-blue-100 to-blue-200 text-blue-800 hover:from-blue-200 hover:to-blue-300 border-blue-400 shadow-lg'"
            @click="changeInputType('image')"
          >
            🖼️ Gambar
          </button>
          <button
            class="px-6 py-3 rounded-lg border-2 border-blue-400 transition-all duration-300 font-bold"
            :class="selectedInputType === 'video' 
              ? 'bg-gradient-to-r from-blue-600 to-blue-700 text-white shadow-2xl' 
              : 'bg-gradient-to-br from-blue-100 to-blue-200 text-blue-800 hover:from-blue-200 hover:to-blue-300 border-blue-400 shadow-lg'"
            @click="changeInputType('video')"
          >
            🎥 Video
          </button>
          <button
            class="px-6 py-3 rounded-lg border-2 border-blue-400 transition-all duration-300 font-bold"
            :class="selectedInputType === 'web' 
              ? 'bg-gradient-to-r from-blue-600 to-blue-700 text-white shadow-2xl' 
              : 'bg-gradient-to-br from-blue-100 to-blue-200 text-blue-800 hover:from-blue-200 hover:to-blue-300 border-blue-400 shadow-lg'"
            @click="changeInputType('web')"
          >
            🌐 URL Web
          </button>
        </div>

        <!-- Input Content -->
        <div v-if="selectedInputType === 'text'" class="flex flex-col gap-4">
          <div class="bg-gradient-to-br from-blue-200 via-blue-100 to-blue-50 rounded-3xl p-4 shadow-inner border-2 border-blue-300">
            <textarea
              ref="textInput"
              v-model="inputText"
              rows="6"
              placeholder="Masukkan teks untuk deteksi... (Tekan Enter untuk deteksi otomatis, Shift+Enter untuk baris baru)"
              @keydown="handleTextareaKeyPress"
              class="w-full p-4 border-2 border-blue-300 rounded-2xl focus:ring-4 focus:ring-blue-400 focus:border-blue-500 resize-none transition-all duration-300 bg-white/95 text-slate-800 placeholder-blue-600 backdrop-blur-sm focus:bg-white font-medium"
            ></textarea>
            <div class="text-xs text-blue-600 mt-2 text-center">
              💡 Tips: Tekan <kbd class="px-2 py-1 bg-blue-200 rounded border border-blue-300">Enter</kbd> untuk deteksi, <kbd class="px-2 py-1 bg-blue-200 rounded border border-blue-300">Shift+Enter</kbd> untuk baris baru
            </div>
          </div>
        </div>

        <div v-if="selectedInputType === 'image'" class="flex flex-col gap-4">
          <label class="cursor-pointer">
            <div class="bg-gradient-to-br from-blue-200 via-blue-100 to-blue-50 rounded-3xl p-4 shadow-inner border-2 border-blue-300">
              <div class="border-2 border-dashed border-blue-400 rounded-2xl p-12 text-center hover:border-blue-600 hover:bg-blue-200/90 transition-all duration-300 bg-white/95 backdrop-blur-sm group shadow-lg">
                <svg class="w-16 h-16 mx-auto mb-4 text-blue-600 group-hover:text-blue-700 transition-colors duration-300" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z"></path>
                </svg>
                <span class="text-blue-900 font-bold text-lg group-hover:text-blue-950 transition-colors duration-300">Pilih Gambar</span>
                <p class="text-blue-700 text-base mt-2 group-hover:text-blue-800 transition-colors duration-300">Klik untuk mengupload gambar (Deteksi otomatis)</p>
              </div>
            </div>
            <input type="file" @change="handleImageUpload" accept="image/*" class="hidden" />
          </label>
          <div v-if="imagePreview" class="mt-4 bg-gradient-to-br from-blue-200 via-blue-100 to-blue-50 rounded-3xl p-4 shadow-inner border-2 border-blue-300">
            <img :src="imagePreview" alt="Preview" class="max-w-md mx-auto rounded-2xl shadow-lg border-2 border-blue-300 w-full hover:border-blue-500 transition-all duration-300" />
          </div>
        </div>

        <div v-if="selectedInputType === 'video'" class="flex flex-col gap-4">
          <label class="cursor-pointer">
            <div class="bg-gradient-to-br from-blue-200 via-blue-100 to-blue-50 rounded-3xl p-4 shadow-inner border-2 border-blue-300">
              <div class="border-2 border-dashed border-blue-400 rounded-2xl p-12 text-center hover:border-blue-600 hover:bg-blue-200/90 transition-all duration-300 bg-white/95 backdrop-blur-sm group shadow-lg">
                <svg class="w-16 h-16 mx-auto mb-4 text-blue-600 group-hover:text-blue-700 transition-colors duration-300" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z"></path>
                </svg>
                <span class="text-blue-900 font-bold text-lg group-hover:text-blue-950 transition-colors duration-300">Pilih Video</span>
                <p class="text-blue-700 text-base mt-2 group-hover:text-blue-800 transition-colors duration-300">Klik untuk mengupload video (Deteksi otomatis)</p>
              </div>
            </div>
            <input type="file" accept="video/*" @change="handleVideoUpload" class="hidden" />
          </label>
          <div v-if="videoPreview" class="mt-4 bg-gradient-to-br from-blue-200 via-blue-100 to-blue-50 rounded-3xl p-4 shadow-inner border-2 border-blue-300">
            <video
              :src="videoPreview"
              controls
              class="max-w-md mx-auto rounded-2xl shadow-lg border-2 border-blue-300 w-full hover:border-blue-500 transition-all duration-300"
            ></video>
          </div>
        </div>

        <div v-if="selectedInputType === 'web'" class="flex flex-col gap-4">
          <div class="bg-gradient-to-br from-blue-200 via-blue-100 to-blue-50 rounded-3xl p-4 shadow-inner border-2 border-blue-300">
            <div class="flex flex-col gap-4">
              <div class="flex gap-2">
                <input
                  v-model="webUrl"
                  type="url"
                  placeholder="Masukkan URL website (contoh: https://example.com) - Tekan Enter untuk deteksi otomatis"
                  @keydown="handleKeyPress"
                  class="flex-1 p-4 border-2 border-blue-300 rounded-2xl focus:ring-4 focus:ring-blue-400 focus:border-blue-500 transition-all duration-300 bg-white/95 text-slate-800 placeholder-blue-600 backdrop-blur-sm focus:bg-white font-medium"
                />
                <button
                  @click="pasteUrl"
                  class="bg-gradient-to-r from-blue-500 to-blue-600 hover:from-blue-600 hover:to-blue-700 text-white font-bold px-6 py-4 rounded-2xl transition-all duration-300 flex items-center gap-2 shadow-lg hover:shadow-xl border-2 border-blue-400"
                  title="Paste URL dari clipboard"
                >
                  <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M8 16H6a2 2 0 01-2-2V6a2 2 0 012-2h8a2 2 0 012 2v2m-6 12h8a2 2 0 002-2v-8a2 2 0 00-2-2h-8a2 2 0 00-2 2v8a2 2 0 002 2z"></path>
                  </svg>
                  Paste
                </button>
              </div>
              <div class="text-sm text-blue-700 bg-blue-100/50 p-3 rounded-xl border border-blue-200">
                <strong>Tips:</strong> Untuk website yang memblokir akses, sistem akan mencoba berbagai metode termasuk Google Cache. 
                <span class="font-semibold">Tekan Enter untuk deteksi otomatis!</span>
              </div>
            </div>
          </div>
        </div>

        <!-- Detect Button -->
        <div class="flex justify-center">
          <button
            :disabled="isDetec"
            @click="handleDetect"
            class="bg-gradient-to-r from-blue-600 via-blue-700 to-blue-800 hover:from-blue-700 hover:via-blue-800 hover:to-blue-900 text-white font-bold px-12 py-4 rounded-2xl transition-all duration-300 flex items-center gap-3 shadow-3xl hover:shadow-4xl disabled:opacity-70 disabled:cursor-not-allowed transform hover:scale-105 text-xl border-2 border-blue-500"
          >
            <svg
              v-if="isDetec"
              class="animate-spin h-6 w-6 text-white"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                class="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                stroke-width="4"
              ></circle>
              <path
                class="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8v8H4z"
              ></path>
            </svg>
            <span class="text-xl">{{ isDetec ? 'Sedang Memproses...' : '🔍 Deteksi Sekarang' }}</span>
          </button>
        </div>
      </div>

      <!-- Result Container -->
      <div v-if="result" class="grid gap-6 px-8 py-8 rounded-3xl bg-gradient-to-br from-blue-200 via-blue-100 to-blue-50 shadow-3xl border-2 border-blue-300">
        <div class="text-3xl font-bold text-slate-800 text-center mb-8">Hasil Deteksi</div>
        
        <div class="flex flex-col items-center gap-8">
          <!-- Informasi URL untuk tipe web -->
          <div v-if="selectedInputType === 'web' && result.source_url" class="w-full max-w-4xl">
            <div class="flex items-center gap-4 bg-white/80 p-4 rounded-2xl border-2 border-blue-300">
              <div class="text-lg font-bold text-blue-800 min-w-max">URL yang dianalisis:</div>
              <div class="text-lg text-blue-600 break-all">{{ result.source_url }}</div>
              <div v-if="result.method_used" class="text-sm bg-blue-100 text-blue-700 px-2 py-1 rounded-full">
                {{ result.method_used === 'backend-direct' ? 'Metode Utama' : 'Metode Alternatif' }}
              </div>
            </div>
          </div>

          <!-- Status Deteksi -->
          <div class="flex items-center gap-6">
            <div class="text-xl font-bold text-slate-800">Status:</div>
            <div
              class="text-xl font-bold px-6 py-3 rounded-2xl border-2 backdrop-blur-sm shadow-2xl"
              :class="
                result?.raw_confidence != null
                  ? (result.raw_confidence > 0.5 
                      ? 'bg-gradient-to-r from-red-200 via-red-100 to-red-50 text-red-900 border-red-400' 
                      : 'bg-gradient-to-r from-green-200 via-green-100 to-green-50 text-green-900 border-green-400')
                  : 'bg-gradient-to-r from-yellow-200 via-yellow-100 to-yellow-50 text-yellow-900 border-yellow-400'
              "
            >
              {{
                result?.raw_confidence != null
                  ? (result.raw_confidence > 0.5
                      ? '❌ Terindikasi Iklan Judi'
                      : '✔ Tidak Terindikasi Iklan Judi')
                  : '⚠ Teks tidak ditemukan'
              }}
            </div>
          </div>
          
          <!-- Persentase -->
          <div class="flex items-center gap-6">
            <div class="text-xl font-bold text-slate-800">Persentase Kata Judi Online:</div>
            <div class="text-xl bg-gradient-to-r from-blue-200 via-blue-100 to-blue-50 text-blue-900 px-6 py-3 rounded-2xl border-2 border-blue-400 font-bold backdrop-blur-sm shadow-2xl">
              {{ result.confidence || '0%' }}
            </div>
          </div>

          <!-- Kata Kunci yang Terdeteksi -->
          <div v-if="getDetectedKeywords().length > 0" class="w-full max-w-4xl">
            <div class="bg-white/80 p-6 rounded-2xl border-2 border-blue-300">
              <div class="text-xl font-bold text-slate-800 mb-4">
                Kata Kunci Judi Online Terdeteksi ({{ getDetectedKeywords().length }}):
              </div>
              <div class="flex flex-wrap gap-2">
                <span 
                  v-for="keyword in getDetectedKeywords()" 
                  :key="keyword"
                  class="bg-gradient-to-r from-orange-200 to-orange-300 text-orange-900 px-3 py-2 rounded-full text-sm font-semibold border border-orange-400 shadow-md hover:scale-105 transition-transform duration-200"
                >
                  🔍 {{ keyword }}
                </span>
              </div>
            </div>
          </div>

          <!-- Teks dengan Highlight Kata Kunci untuk Text -->
          <div v-if="selectedInputType === 'text' && inputText && getDetectedKeywords().length > 0" class="w-full max-w-4xl">
            <div class="bg-white/80 p-6 rounded-2xl border-2 border-blue-300">
              <div class="text-xl font-bold text-slate-800 mb-4">
                Teks dengan Kata Kunci Terdeteksi:
              </div>
              <div class="text-slate-700 bg-blue-50/50 p-4 rounded-xl border border-blue-200 max-h-60 overflow-y-auto leading-relaxed whitespace-pre-wrap">
                <div v-html="highlightKeywordsInText(inputText, getDetectedKeywords())"></div>
              </div>
            </div>
          </div>

          <!-- HASIL VIDEO -->
          <div v-if="selectedInputType === 'video'" class="w-full max-w-4xl">
            <div v-if="getAllVideoOcrText() && getAllVideoOcrText().trim().length > 0" class="mb-6">
              <div class="bg-white/80 p-6 rounded-2xl border-2 border-blue-300">
                <div class="text-xl font-bold text-slate-800 mb-4">
                  Teks yang Dikenali dari Video (OCR):
                  <span class="text-sm font-normal text-blue-600 ml-2">
                    {{ getAllVideoOcrText().length }} karakter
                  </span>
                </div>
                <div class="text-slate-700 bg-blue-50/50 p-4 rounded-xl border border-blue-200 max-h-60 overflow-y-auto leading-relaxed whitespace-pre-wrap">
                  <div v-if="getDetectedKeywords().length > 0" v-html="highlightKeywordsInText(getAllVideoOcrText(), getDetectedKeywords())"></div>
                  <div v-else>{{ getAllVideoOcrText() }}</div>
                </div>
              </div>
            </div>

            <div v-else class="bg-white/80 p-6 rounded-2xl border-2 border-blue-300">
              <div class="text-center py-4 text-gray-500">
                <svg class="w-12 h-12 mx-auto mb-3 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.5" d="M9.172 16.172a4 4 0 015.656 0M9 10h.01M15 10h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                </svg>
                <p class="text-lg">Tidak ada teks yang terdeteksi dalam video</p>
                <p class="text-sm mt-2">Video mungkin tidak mengandung teks atau kualitasnya terlalu rendah untuk OCR</p>
              </div>
            </div>
          </div>

          <!-- HASIL WEB -->
          <div v-if="selectedInputType === 'web'" class="w-full max-w-4xl">
            <div v-if="result.extracted_text" class="mb-6">
              <div class="bg-white/80 p-6 rounded-2xl border-2 border-blue-300">
                <div class="flex justify-between items-center mb-4">
                  <div class="text-xl font-bold text-slate-800">Teks yang Diekstrak dari Website:</div>
                  <div class="text-sm text-blue-600 bg-blue-100 px-3 py-1 rounded-full">
                    {{ result.full_text_length }} karakter
                  </div>
                </div>
                <div class="text-slate-700 bg-blue-50/50 p-4 rounded-xl border border-blue-200 max-h-60 overflow-y-auto leading-relaxed whitespace-pre-wrap">
                  <div v-if="getDetectedKeywords().length > 0" v-html="highlightKeywordsInText(result.extracted_text, getDetectedKeywords())"></div>
                  <div v-else>{{ result.extracted_text }}</div>
                </div>
                <div v-if="result.full_text_length > 2000" class="text-sm text-blue-600 mt-2 text-center">
                  *Teks dipotong untuk tampilan. {{ result.full_text_length - 2000 }} karakter lainnya tidak ditampilkan.
                </div>
              </div>
            </div>
          </div>

          <!-- OCR Text (untuk gambar) -->
          <div v-if="selectedInputType === 'image' && result.ocr_text" class="w-full max-w-4xl">
            <div class="bg-white/80 p-6 rounded-2xl border-2 border-blue-300">
              <div class="text-xl font-bold text-slate-800 mb-4">Teks yang Dikenali (OCR):</div>
              <div class="text-slate-700 bg-blue-50/50 p-4 rounded-xl border border-blue-200 max-h-60 overflow-y-auto">
                <div v-if="getDetectedKeywords().length > 0" v-html="highlightKeywordsInText(result.ocr_text, getDetectedKeywords())"></div>
                <div v-else>{{ result.ocr_text }}</div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Empty State -->
      <div v-if="!result" class="text-center py-16">
        <div class="text-gray-500 text-lg">
          Pilih jenis input dan masukkan konten untuk memulai deteksi
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* Custom scrollbar */
.text-slate-700::-webkit-scrollbar {
  width: 6px;
}

.text-slate-700::-webkit-scrollbar-track {
  background: #f1f5f9;
  border-radius: 10px;
}

.text-slate-700::-webkit-scrollbar-thumb {
  background: #cbd5e1;
  border-radius: 10px;
}

.text-slate-700::-webkit-scrollbar-thumb:hover {
  background: #94a3b8;
}
</style>