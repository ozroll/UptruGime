import urllib.parse

from core.lead_verifier import is_mobile_e164

class WhatsAppDispatcher:
    def __init__(self):
        pass

    def generate_outreach_payload(self, lead_data, site_url):
        """
        Generates a high-converting, localized WhatsApp outreach message 
        tailored for South African township business owners.
        """
        business_name = lead_data.get("name", "Local Business")
        category = lead_data.get("category", "Services")
        owner_phone = lead_data.get("phone", "+27000000000")

        # Clean phone number format for WhatsApp API links
        clean_phone = ''.join(filter(str.isdigit, owner_phone))
        if not clean_phone.startswith("27"):
            clean_phone = "27" + clean_phone.lstrip("0")

        message = (
            f"Sawubona! 👋 I was looking around {category} providers in our area and noticed "
            f"*{business_name}* doesn't have an online booking/showcase page yet.\n\n"
            f"Our AI agency (UpTru) built a professional, lightning-fast mobile website specifically for your business as a sample: "
            f"{site_url}\n\n"
            f"It features custom styling, mobile optimization, and your direct contact info. "
            f"Would you like to claim it today?"
        )

        encoded_message = urllib.parse.quote(message)
        # Landlines (011, 021, ...) cannot receive WhatsApp chats: only
        # build the wa.me link for mobile ranges.
        mobile = is_mobile_e164(clean_phone)
        whatsapp_link = (f"https://wa.me/{clean_phone}?text={encoded_message}"
                         if mobile else "")

        payload = {
            "business_name": business_name,
            "target_phone": clean_phone,
            "outreach_message": message,
            "whatsapp_click_url": whatsapp_link,
            "whatsapp_available": mobile,
        }

        return payload

if __name__ == "__main__":
    dispatcher = WhatsAppDispatcher()
    sample_lead = {
        "name": "Daveyton Panel Beaters",
        "category": "Automotive Repair",
        "phone": "+27 11 555 0192"
    }
    sample_url = "https://uptrugime.co.za/sites/daveyton_panel_beaters/index.html"
    
    result = dispatcher.generate_outreach_payload(sample_lead, sample_url)
    print("Generated WhatsApp Outreach Dispatcher Payload:")
    print(result["whatsapp_click_url"])
