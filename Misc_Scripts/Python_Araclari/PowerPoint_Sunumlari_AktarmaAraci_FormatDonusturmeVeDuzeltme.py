from pptx import Presentation
from docx import Document
import os

def replace_text_in_pptx(pptx_path, docx_path, output_path):
    try:
        # PowerPoint ve Word dosyalarını yükleyin
        ppt = Presentation(pptx_path)
        doc = Document(docx_path)
        
        # Word belgesinden metinleri çıkarın
        word_texts = [para.text for para in doc.paragraphs if para.text.strip() != ""]
        
        # Word metinleri için bir sayaç başlatın
        word_text_index = 0
        
        # PowerPoint sunumundaki slaytlar ve şekiller arasında dolaşın
        for slide_index, slide in enumerate(ppt.slides):
            for shape_index, shape in enumerate(slide.shapes):
                if shape.has_text_frame:
                    # Şekildeki metni, Word belgesindeki ilgili metinle değiştirin
                    if word_text_index < len(word_texts):
                        text_frame = shape.text_frame
                        for paragraph in text_frame.paragraphs:
                            for run in paragraph.runs:
                                # Mevcut biçimlendirmeyi sakla
                                font = run.font
                                # Yeni metni mevcut biçimlendirme ile değiştir
                                run.text = word_texts[word_text_index]
                                run.font.size = font.size
                                run.font.bold = font.bold
                                run.font.italic = font.italic
                                run.font.underline = font.underline
                                if font.color and font.color.type == 1:  # Check if color type is RGB
                                    run.font.color.rgb = font.color.rgb
                                run.font.name = font.name
                        print(f"Slide {slide_index + 1}, Shape {shape_index + 1}: Text replaced with '{word_texts[word_text_index]}'")
                        word_text_index += 1
        
        # Değiştirilen PowerPoint sunumunu kaydedin
        ppt.save(output_path)
        print(f"The text in {pptx_path} has been successfully replaced with text from {docx_path} and saved as {output_path}.")
    except Exception as e:
        print(f"An error occurred: {e}")

# Dosya yollarını tanımlayın
pptx_path = "ITOP Dashboard_EMEA_Aug24.pptx"
docx_path = "EMEA Monthly Reports_Aug24.docx"

# Betik adından türetilmiş sonuçlar için klasör oluştur
SCRIPT_NAME = os.path.splitext(os.path.basename(__file__))[0]
RESULTS_DIR = f"{SCRIPT_NAME}_results"
os.makedirs(RESULTS_DIR, exist_ok=True)

# Çıktı dosyasının tam yolu
output_filename = "modified_presentation.pptx"
output_path = os.path.join(RESULTS_DIR, output_filename)

# PowerPoint sunumundaki metinleri değiştirmek için fonksiyonu çağırın
replace_text_in_pptx(pptx_path, docx_path, output_path)

# İşlem bitince kapanmaması için bekleme ekleyin
input("Press Enter to exit...")
