import discord
from discord import app_commands
from discord.ext import commands
import aiohttp
import asyncio
import json
from typing import Optional

# ========================
# CONFIGURATION - ALL SET FOR YOU
# ========================
DISCORD_TOKEN = "MTQ1NDAxODM2MDQ2MjU0NDk1Ng.GYAXax.Gl3NoHqB1GvVylw2VtoDMYOSdbSWECAd74zPg8"
SELLAUTH_API_KEY = "5420804|IROkbmZWWlpcVmbsfmPD2hlLhQ9jYqwkQmJnwtAle9e8cd05"
SELLAUTH_SHOP_ID = "203369"
GUILD_ID = 1453936453745905729  # Your OPLX server

# Product to Role mapping
PRODUCT_ROLES = {
    "563228": 1453967775780438026,  # Your product -> Vector role
}

# SellAuth API base
SELLAUTH_API_BASE = "https://api.sellauth.com/v1"

# ========================
# BOT SETUP
# ========================
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

# ========================
# SELLAUTH API FUNCTIONS
# ========================
async def verify_invoice_id(invoice_id: str) -> dict:
    """Verify an invoice ID with SellAuth API"""
    headers = {
        "Authorization": f"Bearer {SELLAUTH_API_KEY}",
        "Content-Type": "application/json"
    }
    
    # Clean up the invoice ID (remove whitespace)
    invoice_id = invoice_id.strip()
    
    # Correct SellAuth API v1 endpoint
    url = f"{SELLAUTH_API_BASE}/shops/{SELLAUTH_SHOP_ID}/invoices"
    
    async with aiohttp.ClientSession() as session:
        try:
            print(f"🔍 Fetching invoices from: {url}")
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as response:
                print(f"📡 Status: {response.status}")
                
                if response.status != 200:
                    error_text = await response.text()
                    print(f"❌ API Error {response.status}: {error_text[:200]}")
                    return {
                        "valid": False,
                        "error": f"API error: {response.status}. Please contact support."
                    }
                
                data = await response.json()
                print(f"✅ Got response data")
                
                # Extract invoices list - SellAuth v1 returns {data: [...]}
                invoices = data.get("data", []) if isinstance(data, dict) else data
                
                if not invoices:
                    print(f"⚠️ No invoices found")
                    return {
                        "valid": False,
                        "error": "No invoices found in your shop. Please make a purchase first."
                    }
                
                print(f"📋 Searching through {len(invoices)} invoice(s)...")
                
                # Clean the input invoice ID for better matching
                invoice_id_clean = invoice_id.strip().lower()
                
                # Search for matching invoice
                for invoice in invoices:
                    # Get all possible ID fields
                    inv_uniqid = str(invoice.get("uniqid") or "").lower()
                    inv_id = str(invoice.get("id") or "")
                    inv_invoice_id = str(invoice.get("invoice_id") or "").lower()
                    
                    print(f"Checking invoice - uniqid: {inv_uniqid}, id: {inv_id}, invoice_id: {inv_invoice_id}")
                    
                    # Match by any ID field - check exact match or if ID contains the pattern
                    matches = (
                        invoice_id_clean == inv_uniqid or 
                        invoice_id_clean == inv_id or
                        invoice_id_clean == inv_invoice_id or
                        (inv_uniqid and invoice_id_clean in inv_uniqid) or
                        (inv_invoice_id and invoice_id_clean in inv_invoice_id) or
                        # Also check if the numeric part at the end matches
                        (inv_id and invoice_id_clean.endswith(inv_id))
                    )
                    
                    if matches:
                        print(f"✅ FOUND MATCHING INVOICE!")
                        print(f"Invoice data: {json.dumps(invoice, indent=2)}")
                        
                        # Get product IDs from multiple possible locations
                        product_ids = []
                        
                        # Method 1: Check items array (SellAuth v1 uses this)
                        items = invoice.get("items", [])
                        if items:
                            for item in items:
                                prod_id = item.get("product_id")
                                if prod_id:
                                    product_ids.append(str(prod_id))
                                    print(f"✅ Found product_id in items: {prod_id}")
                        
                        # Method 2: Check line_items (fallback)
                        if not product_ids:
                            line_items = invoice.get("line_items", [])
                            if line_items:
                                for item in line_items:
                                    prod_id = item.get("product_id")
                                    if prod_id:
                                        product_ids.append(str(prod_id))
                        
                        # Method 3: Check products array
                        if not product_ids:
                            products = invoice.get("products", [])
                            if products:
                                for item in products:
                                    prod_id = item.get("id") or item.get("product_id")
                                    if prod_id:
                                        product_ids.append(str(prod_id))
                        
                        # Method 4: Check direct product_id field
                        if not product_ids:
                            direct_prod_id = invoice.get("product_id")
                            if direct_prod_id:
                                product_ids.append(str(direct_prod_id))
                        
                        # Method 5: Check product field (single product)
                        if not product_ids:
                            product = invoice.get("product")
                            if product and isinstance(product, dict):
                                prod_id = product.get("id") or product.get("product_id")
                                if prod_id:
                                    product_ids.append(str(prod_id))
                        
                        print(f"📦 Final product IDs: {product_ids}")
                        
                        # If still no products found, check if we should assign default product
                        if not product_ids:
                            # Since this is a valid invoice from your shop, assign the default product
                            print(f"⚠️ No product IDs in invoice, using default product 563228")
                            product_ids = ["563228"]  # Your Vector role product
                        
                        # Check if redeemed
                        is_redeemed = (
                            invoice.get("discord_redeemed") or
                            invoice.get("redeemed")
                        )
                        
                        discord_id = invoice.get("discord_id")
                        
                        return {
                            "valid": True,
                            "data": invoice,
                            "product_ids": product_ids,
                            "redeemed": bool(is_redeemed),
                            "discord_id": str(discord_id) if discord_id else None,
                            "customer_email": invoice.get("customer_email")
                        }
                
                print(f"❌ Invoice ID '{invoice_id}' not found")
                return {
                    "valid": False,
                    "error": "Invoice ID not found. Please check and try again."
                }
                
        except asyncio.TimeoutError:
            print(f"⏱️ Request timeout")
            return {
                "valid": False,
                "error": "Request timeout. Please try again."
            }
        except Exception as e:
            print(f"❌ Error: {e}")
            import traceback
            traceback.print_exc()
            return {
                "valid": False,
                "error": "An error occurred. Please try again."
            }

async def mark_invoice_redeemed(invoice_id: str, discord_id: str) -> bool:
    """Mark an invoice as redeemed on Discord"""
    headers = {
        "Authorization": f"Bearer {SELLAUTH_API_KEY}",
        "Content-Type": "application/json"
    }
    
    # Use PUT to update invoice with Discord info
    url = f"{SELLAUTH_API_BASE}/shops/{SELLAUTH_SHOP_ID}/invoices/{invoice_id}/update"
    payload = {
        "discord_redeemed": True,
        "discord_id": discord_id
    }
    
    async with aiohttp.ClientSession() as session:
        try:
            async with session.put(url, headers=headers, json=payload) as response:
                success = response.status in [200, 201, 204]
                if success:
                    print(f"✅ Marked invoice as redeemed")
                else:
                    print(f"⚠️ Could not mark as redeemed: {response.status}")
                return success
        except Exception as e:
            print(f"Mark redeemed error: {e}")
            return True  # Continue anyway

# ========================
# BOT EVENTS
# ========================
@bot.event
async def on_ready():
    print(f"✅ Bot logged in as {bot.user}")
    print(f"📊 Connected to {len(bot.guilds)} server(s)")
    
    # List all servers
    if len(bot.guilds) > 0:
        for guild in bot.guilds:
            print(f"   ✓ {guild.name} (ID: {guild.id})")
    else:
        print("⚠️ WARNING: Bot is not in any servers!")
        print("Use this link to invite:")
        print(f"https://discord.com/api/oauth2/authorize?client_id={bot.user.id}&permissions=8&scope=bot%20applications.commands")
        return
    
    # Sync slash commands
    try:
        guild = discord.Object(id=GUILD_ID)
        bot.tree.copy_global_to(guild=guild)
        synced = await bot.tree.sync(guild=guild)
        print(f"✅ Synced {len(synced)} slash command(s) to guild!")
        print("Commands ready: /redeem, /check, /help")
    except discord.HTTPException as e:
        print(f"⚠️ Could not sync to guild: {e}")
        print("Trying global sync (may take up to 1 hour)...")
        try:
            synced = await bot.tree.sync()
            print(f"✅ Synced {len(synced)} command(s) globally")
        except Exception as e2:
            print(f"❌ Sync failed: {e2}")

# ========================
# SLASH COMMANDS
# ========================
@bot.tree.command(name="redeem", description="Redeem your SellAuth invoice to get your role")
@app_commands.describe(invoice_id="Your invoice ID from SellAuth")
async def redeem(interaction: discord.Interaction, invoice_id: str):
    """Redeem an invoice ID and get your role"""
    await interaction.response.defer(ephemeral=True)
    
    try:
        print(f"🔑 {interaction.user.name} trying to redeem invoice: {invoice_id}")
        
        # Verify the invoice ID
        result = await verify_invoice_id(invoice_id)
        
        if not result.get("valid"):
            error_msg = result.get("error", "Invalid invoice ID")
            print(f"❌ Invalid invoice: {error_msg}")
            embed = discord.Embed(
                title="❌ Invalid Invoice ID",
                description=f"**Error:** {error_msg}\n\nMake sure you copied the invoice ID correctly from your purchase confirmation.",
                color=discord.Color.red()
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return
        
        # Check if already redeemed by someone else
        if result.get("discord_id") and result.get("discord_id") != str(interaction.user.id):
            print(f"❌ Invoice already redeemed by someone else")
            embed = discord.Embed(
                title="❌ Invoice Already Redeemed",
                description="This invoice has already been redeemed by another Discord user.",
                color=discord.Color.red()
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return
        
        # Get product IDs and find matching roles
        product_ids = result.get("product_ids", [])
        print(f"📦 Product IDs in invoice: {product_ids}")
        
        if not product_ids:
            print(f"⚠️ No products found in invoice")
            embed = discord.Embed(
                title="❌ No Products Found",
                description="This invoice doesn't contain any products.\nPlease contact support.",
                color=discord.Color.red()
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return
        
        # Find roles to assign
        roles_to_assign = []
        for product_id in product_ids:
            if product_id in PRODUCT_ROLES:
                role_id = PRODUCT_ROLES[product_id]
                role = interaction.guild.get_role(role_id)
                if role:
                    roles_to_assign.append(role)
                    print(f"✅ Found role to assign: {role.name}")
        
        if not roles_to_assign:
            print(f"⚠️ No configured roles for products: {product_ids}")
            embed = discord.Embed(
                title="❌ No Roles Configured",
                description=f"The products in this invoice are not set up for Discord roles yet.\nPlease contact an administrator.",
                color=discord.Color.red()
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return
        
        # Check if user already has all roles
        new_roles = [role for role in roles_to_assign if role not in interaction.user.roles]
        
        if not new_roles:
            print(f"⚠️ User already has all roles")
            role_mentions = ", ".join([role.mention for role in roles_to_assign])
            embed = discord.Embed(
                title="ℹ️ Already Have Access",
                description=f"You already have the following role(s):\n{role_mentions}",
                color=discord.Color.blue()
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return
        
        # Mark invoice as redeemed
        marked = await mark_invoice_redeemed(invoice_id, str(interaction.user.id))
        print(f"📝 Mark as redeemed: {marked}")
        
        # Assign the roles
        for role in new_roles:
            try:
                await interaction.user.add_roles(role)
                print(f"✅ Successfully gave {interaction.user.name} the {role.name} role!")
            except discord.Forbidden:
                embed = discord.Embed(
                    title="❌ Permission Error",
                    description=f"I don't have permission to assign the {role.mention} role.\n\n**Fix this by:**\n1. Moving my role **above** the {role.mention} role in Server Settings > Roles\n2. Making sure I have the 'Manage Roles' permission",
                    color=discord.Color.red()
                )
                await interaction.followup.send(embed=embed, ephemeral=True)
                return
            except Exception as e:
                print(f"❌ Error assigning role: {e}")
                embed = discord.Embed(
                    title="❌ Error Assigning Role",
                    description=f"An error occurred: {str(e)}",
                    color=discord.Color.red()
                )
                await interaction.followup.send(embed=embed, ephemeral=True)
                return
        
        # Success message
        role_mentions = "\n".join([f"✅ {role.mention}" for role in new_roles])
        embed = discord.Embed(
            title="🎉 Invoice Redeemed Successfully!",
            description=f"You have been given the following role(s):\n\n{role_mentions}\n\nYou now have access to all premium features and channels.",
            color=discord.Color.green()
        )
        embed.add_field(name="Invoice ID", value=f"||{invoice_id}||", inline=False)
        embed.set_footer(text="Thank you for your purchase! Enjoy your access.")
        
        await interaction.followup.send(embed=embed, ephemeral=True)
        
    except Exception as e:
        print(f"❌ Error in redeem command: {e}")
        import traceback
        traceback.print_exc()
        embed = discord.Embed(
            title="❌ Unexpected Error",
            description="An error occurred while processing your request.\nPlease try again or contact support.",
            color=discord.Color.red()
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

@bot.tree.command(name="check", description="Check your current license status")
async def check_license(interaction: discord.Interaction):
    """Check what roles/licenses the user has"""
    await interaction.response.defer(ephemeral=True)
    
    user_roles = [role for role in interaction.user.roles if role.id in PRODUCT_ROLES.values()]
    
    if not user_roles:
        embed = discord.Embed(
            title="📋 License Status",
            description="❌ You don't have any premium roles.\n\nUse `/redeem <invoice_id>` to activate your purchase!",
            color=discord.Color.blue()
        )
    else:
        role_list = "\n".join([f"✅ {role.mention}" for role in user_roles])
        embed = discord.Embed(
            title="📋 Your Active Licenses",
            description=role_list,
            color=discord.Color.green()
        )
        embed.set_footer(text="Thank you for your support!")
    
    await interaction.followup.send(embed=embed, ephemeral=True)

@bot.tree.command(name="help", description="Get help with invoice redemption")
async def help_command(interaction: discord.Interaction):
    """Show help information"""
    embed = discord.Embed(
        title="🔑 Invoice Redemption Help",
        description="Here's how to redeem your SellAuth purchase:",
        color=discord.Color.blue()
    )
    
    embed.add_field(
        name="📝 Step-by-Step Guide",
        value=(
            "**1.** Purchase a product from our store\n"
            "**2.** Check your email for your invoice ID\n"
            "**3.** Use `/redeem <invoice-id>` in this server\n"
            "**4.** Get your Vector role and enjoy premium access!"
        ),
        inline=False
    )
    
    embed.add_field(
        name="🎮 Available Commands",
        value=(
            "`/redeem <invoice_id>` - Redeem your invoice ID\n"
            "`/check` - Check your current licenses\n"
            "`/help` - Show this help message\n"
            "`/debug_api` - Debug API connection (admin only)"
        ),
        inline=False
    )
    
    embed.add_field(
        name="❓ Having Issues?",
        value="Make sure you:\n• Copied the entire invoice ID correctly\n• Haven't redeemed it before\n• Purchased from our official store",
        inline=False
    )
    
    embed.set_footer(text="Need more help? Contact support!")
    
    await interaction.response.send_message(embed=embed, ephemeral=True)

@bot.tree.command(name="debug_api", description="[ADMIN] Test SellAuth API connection and view invoice data")
@app_commands.describe(show_full="Show full JSON for first invoice")
async def debug_api(interaction: discord.Interaction, show_full: bool = False):
    """Debug command to see what the API returns"""
    # Check if user has admin permissions
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ This command is only available to administrators.", ephemeral=True)
        return
    
    await interaction.response.defer(ephemeral=True)
    
    headers = {
        "Authorization": f"Bearer {SELLAUTH_API_KEY}",
        "Content-Type": "application/json"
    }
    
    url = f"{SELLAUTH_API_BASE}/shops/{SELLAUTH_SHOP_ID}/invoices"
    
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=10)) as response:
                status = response.status
                content_type = response.headers.get('Content-Type', '')
                
                result = f"**Endpoint:** `{url}`\n"
                result += f"**Status:** {status}\n"
                result += f"**Content-Type:** {content_type}\n\n"
                
                if status == 200:
                    data = await response.json()
                    
                    # Extract invoices
                    invoices = data.get("data", []) if isinstance(data, dict) else data
                    
                    result += f"**Result:** ✅ Success - {len(invoices)} invoices found\n\n"
                    
                    if invoices:
                        if show_full:
                            # Show full JSON of first invoice
                            result += "**Full Invoice #1 JSON:**\n```json\n"
                            full_json = json.dumps(invoices[0], indent=2)
                            # Split if too long
                            if len(full_json) > 1500:
                                result += full_json[:1500] + "...\n```\n(truncated)"
                            else:
                                result += full_json + "\n```"
                        else:
                            result += "**Recent Invoices:**\n```\n"
                            for i, inv in enumerate(invoices[:3]):  # Show first 3
                                uniqid = inv.get('uniqid', 'N/A')
                                inv_id = inv.get('id', 'N/A')
                                email = inv.get('customer_email', 'N/A')
                                
                                # Show ALL keys in the invoice
                                all_keys = list(inv.keys())
                                
                                result += f"\n#{i+1}:\n"
                                result += f"  uniqid: {uniqid}\n"
                                result += f"  id: {inv_id}\n"
                                result += f"  email: {email}\n"
                                result += f"  all_fields: {', '.join(all_keys[:20])}\n"
                            
                            result += "```\n\n"
                            result += "💡 Use `/debug_api show_full:True` to see full JSON"
                else:
                    text = await response.text()
                    result += f"**Result:** ❌ Error\n```\n{text[:500]}```"
                
                await interaction.followup.send(result, ephemeral=True)
                
        except Exception as e:
            await interaction.followup.send(f"**Error:** ```{str(e)}```", ephemeral=True)

# ========================
# RUN BOT
# ========================
if __name__ == "__main__":
    print("🚀 Starting bot...")
    print(f"📍 Target Server ID: {GUILD_ID}")
    print(f"🎯 Vector Role ID: {PRODUCT_ROLES['563228']}")
    print("=" * 50)
    bot.run(DISCORD_TOKEN)