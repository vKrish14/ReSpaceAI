from __future__ import annotations

from html import escape
import uuid

from application.frontend.common import *


CATEGORIES = [
    'Bed', 'Sofa', 'Sectional', 'Armchair', 'Bedside table', 'Coffee table',
    'Dining table', 'Dining chair', 'Desk', 'Office chair', 'Wardrobe',
    'Cabinet', 'Bookshelf', 'Side table', 'TV unit', 'Floor lamp',
    'Chair', 'Table', 'Shelf', 'Storage', 'Other',
]


def _matches(item, query, category):
    return (
        query.casefold() in f"{item.get('name', '')} {item.get('category', '')}".casefold()
        and (category == 'All categories' or item.get('category') == category)
    )


def _show_furniture_photo(item, key):
    path = item.get('image_path')
    if path and Path(path).is_file():
        st.image(path, width='stretch')
    else:
        st.markdown(
            '<div class="photo-placeholder compact"><span>FURNITURE PHOTO</span><i>No photograph added</i></div>',
            unsafe_allow_html=True,
        )


def _furniture_details(item, *, source=False):
    name = escape(str(item.get('name') or 'Untitled furniture'))
    category = escape(str(item.get('category') or 'Other'))
    quantity = int(item.get('quantity') or 1)
    width, depth, height = (float(item.get(key) or 0) for key in ('width', 'depth', 'height'))
    st.markdown(
        f'<div class="inventory-card-title">{name}</div>'
        f'<div class="inventory-card-meta">{category} · Qty {quantity}</div>'
        f'<div class="dimension-line">{width:g} × {depth:g} × {height:g} m <span>(L × W × H)</span></div>',
        unsafe_allow_html=True,
    )
    finishes = ' · '.join(str(value).strip() for value in (item.get('material'), item.get('colour')) if value and str(value).strip())
    st.caption(finishes or 'Finish details not specified')
    image_path = item.get('image_path')
    cutout_path = item.get('cutout_path')
    from application.backend.image_compositor import valid_transparent_cutout
    if image_path and Path(image_path).is_file():
        processed = valid_transparent_cutout(cutout_path)
        processing = item.get('image_processing_status') or ('cutout-ready · foreground verified' if processed else 'photo-only · original preserved')
        st.markdown(
            f"<span class='inventory-selected-badge'>{escape(str(processing).upper()) if processed else 'PHOTO SAVED · ORIGINAL PRESERVED'}</span>",
            unsafe_allow_html=True,
        )
    if item.get('notes'):
        with st.expander('Details and image processing'):
            st.caption(item['notes'])
            if item.get('source_license'):
                st.caption('Image license · ' + str(item['source_license']))
            if item.get('source_image_url'):
                url = escape(str(item['source_image_url']), quote=True)
                st.markdown(f'<a href="{url}" target="_blank" rel="noopener">View original image source</a>', unsafe_allow_html=True)
    if source:
        st.markdown('<span class="inventory-source-badge">SAVED LIBRARY ITEM</span>', unsafe_allow_html=True)


def _add_new_furniture(project):
    with st.expander('＋ Add new furniture', expanded=not bool(project['furniture'])):
        st.caption('Create a project specific piece with measured dimensions. You can also save a reusable copy to your Furniture Library.')
        with st.form('new_project_furniture'):
            a, b, c = st.columns([1.4, 1, .7])
            name = a.text_input('Furniture name', placeholder='Three seater sofa')
            category = b.selectbox('Category', CATEGORIES)
            quantity = c.number_input('Quantity', min_value=1, max_value=50, value=1, step=1)
            a, b, c = st.columns(3)
            length = a.number_input('Length · m', min_value=.1, max_value=20., value=1.8, step=.05)
            width = b.number_input('Width · m', min_value=.1, max_value=20., value=.8, step=.05)
            height = c.number_input('Height · m', min_value=.1, max_value=20., value=.8, step=.05)
            a, b, c = st.columns(3)
            colour = a.text_input('Colour', 'Natural')
            material = b.text_input('Material')
            style = c.text_input('Style')
            photo = st.file_uploader('Furniture photograph', type=['jpg', 'jpeg', 'png', 'webp'])
            notes = st.text_input('Notes')
            reusable = st.checkbox('Also save to reusable Furniture Library')
            add = st.form_submit_button('Add furniture to this room', type='primary', icon=':material/add:')

        if not add:
            return
        if not name.strip():
            st.error('Enter a furniture name before adding this piece.')
            return
        try:
            photo_path = image_save(photo, 'furniture', project['id'], str(uuid.uuid4()) + '.jpg') if photo else None
            item = Furniture(
                id=str(uuid.uuid4()), name=name.strip(), category=category, quantity=int(quantity),
                width=length, depth=width, height=height, colour=colour.strip(), material=material.strip(),
                style=style.strip(), image_path=photo_path, notes=notes.strip(),
            )
        except (ValueError, ValidationError) as exc:
            st.error(f'Furniture could not be added: {exc}')
            return

        item_data = item.model_dump()
        store.save_furniture(project['id'], item_data)
        if reusable:
            source_id = save_reusable_copy(item_data)
            store.save_furniture(project['id'], {**item_data, 'source_library_id': source_id})
        st.session_state.pending_notice = f'{item.name} added to this room.'
        st.rerun()


def _project_inventory(project, items):
    section_title('Furniture in this room', f'{len(items)} PIECES')
    if not items:
        st.markdown(
            '<div class="quiet-empty">This room has no furniture yet. Add a new piece or select one from your saved library above.</div>',
            unsafe_allow_html=True,
        )
        return

    cards = st.columns(min(3, len(items)), gap='medium')
    for index, item in enumerate(items):
        with cards[index % len(cards)]:
            with st.container(border=True):
                _show_furniture_photo(item, f'project-{item["id"]}')
                _furniture_details(item, source=bool(item.get('source_library_id')))
                with st.expander('Edit furniture'):
                    with st.form('edit_project_furniture_' + item['id']):
                        name = st.text_input('Furniture name', item['name'])
                        category = st.selectbox(
                            'Category', CATEGORIES,
                            index=CATEGORIES.index(item['category']) if item['category'] in CATEGORIES else CATEGORIES.index('Other'),
                        )
                        a, b, c = st.columns(3)
                        length = a.number_input('Length · m', .1, 20., float(item['width']), .05, key='len_' + item['id'])
                        width = b.number_input('Width · m', .1, 20., float(item['depth']), .05, key='wid_' + item['id'])
                        height = c.number_input('Height · m', .1, 20., float(item['height']), .05, key='hei_' + item['id'])
                        quantity = st.number_input('Quantity', 1, 50, int(item['quantity']), 1, key='qty_' + item['id'])
                        a, b = st.columns(2)
                        colour = a.text_input('Colour', item.get('colour') or '', key='colour_' + item['id'])
                        material = b.text_input('Material', item.get('material') or '', key='material_' + item['id'])
                        style = st.text_input('Style', item.get('style') or '', key='style_' + item['id'])
                        notes = st.text_area('Notes', item.get('notes') or '', key='notes_' + item['id'])
                        photo = st.file_uploader('Replace photograph', type=['jpg', 'jpeg', 'png', 'webp'], key='photo_' + item['id'])
                        save = st.form_submit_button('Save furniture changes', type='primary', icon=':material/save:')
                    if save:
                        if not name.strip():
                            st.error('Enter a furniture name before saving.')
                        else:
                            try:
                                photo_path = image_save(photo, 'furniture', project['id'], item['id'] + '.jpg') if photo else item.get('image_path')
                                updated = {
                                    **item, 'name': name.strip(), 'category': category, 'width': length,
                                    'depth': width, 'height': height, 'quantity': int(quantity),
                                    'colour': colour.strip(), 'material': material.strip(), 'style': style.strip(),
                                    'notes': notes.strip(), 'image_path': photo_path,
                                    'cutout_path': None if photo else item.get('cutout_path'),
                                    'image_processing_status': 'photo-only · foreground not yet extracted' if photo else item.get('image_processing_status','photo-only · original preserved'),
                                }
                                Furniture(**{key: value for key, value in updated.items() if key in Furniture.model_fields})
                                store.save_furniture(project['id'], updated)
                                st.session_state.pending_notice = 'Furniture details saved to this room.'
                                st.rerun()
                            except (ValueError, ValidationError) as exc:
                                st.error(f'Furniture could not be saved: {exc}')

                actions = st.columns(2)
                if item.get('source_library_id'):
                    actions[0].button('Saved to library', disabled=True, key='source_' + item['id'])
                elif actions[0].button('Save to library', key='save_library_' + item['id'], icon=':material/bookmark_add:'):
                    source_id = save_reusable_copy(item)
                    store.save_furniture(project['id'], {**item, 'source_library_id': source_id})
                    st.session_state.pending_notice = 'A reusable copy was saved; this room keeps its own editable furniture record.'
                    st.rerun()
                remove_key = 'confirm_remove_project_' + item['id']
                if not st.session_state.get(remove_key):
                    if actions[1].button('Remove from project', key='remove_project_' + item['id'], icon=':material/remove_circle_outline:'):
                        st.session_state[remove_key] = True
                        st.rerun()
                else:
                    st.warning(f'Remove **{item["name"]}** from this room? The saved Furniture Library item will remain unchanged.')
                    confirm_col, cancel_col = st.columns(2)
                    if confirm_col.button('Confirm removal', type='primary', key='confirm_remove_' + item['id']):
                        store.delete_furniture(item['id'])
                        st.session_state.pop(remove_key, None)
                        st.session_state.pending_notice = 'Furniture removed from this room. The saved library item remains available.'
                        st.rerun()
                    if cancel_col.button('Keep furniture', key='cancel_remove_' + item['id']):
                        st.session_state.pop(remove_key, None)
                        st.rerun()


def _edit_library_item(item):
    with st.expander('Edit saved library item'):
        st.caption('These are reusable source details. Existing room projects keep their own independent copies.')
        with st.form('edit_library_item_' + item['id']):
            name = st.text_input('Library furniture name', item['name'])
            category = st.selectbox(
                'Library category', CATEGORIES,
                index=CATEGORIES.index(item['category']) if item['category'] in CATEGORIES else CATEGORIES.index('Other'),
            )
            a, b, c = st.columns(3)
            length = a.number_input('Library length · m', .1, 20., float(item['width']), .05, key='library_len_' + item['id'])
            width = b.number_input('Library width · m', .1, 20., float(item['depth']), .05, key='library_wid_' + item['id'])
            height = c.number_input('Library height · m', .1, 20., float(item['height']), .05, key='library_hei_' + item['id'])
            quantity = st.number_input('Default library quantity', 1, 50, int(item['quantity']), 1, key='library_qty_' + item['id'])
            a, b = st.columns(2)
            colour = a.text_input('Library colour', item.get('colour') or '', key='library_colour_' + item['id'])
            material = b.text_input('Library material', item.get('material') or '', key='library_material_' + item['id'])
            style = st.text_input('Library style', item.get('style') or '', key='library_style_' + item['id'])
            notes = st.text_area('Library notes', item.get('notes') or '', key='library_notes_' + item['id'])
            photo = st.file_uploader('Replace library photograph', type=['jpg', 'jpeg', 'png', 'webp'], key='library_photo_' + item['id'])
            save = st.form_submit_button('Save library item', type='primary', icon=':material/save:')
        if save:
            if not name.strip():
                st.error('Enter a furniture name before saving.')
                return
            try:
                photo_path = image_save(photo, 'furniture/library', item['id'], 'furniture.jpg') if photo else item.get('image_path')
                updated = {
                    **item, 'name': name.strip(), 'category': category, 'width': length,
                    'depth': width, 'height': height, 'quantity': int(quantity),
                    'colour': colour.strip(), 'material': material.strip(), 'style': style.strip(),
                    'notes': notes.strip(), 'image_path': photo_path,
                    'cutout_path': None if photo else item.get('cutout_path'),
                    'image_processing_status': 'photo-only · foreground not yet extracted' if photo else item.get('image_processing_status','photo-only · original preserved'),
                }
                Furniture(**{key: value for key, value in updated.items() if key in Furniture.model_fields})
                store.save_library_item(updated)
                st.session_state.pending_notice = 'Reusable library item updated. Existing room copies are unchanged.'
                st.rerun()
            except (ValueError, ValidationError) as exc:
                st.error(f'Library item could not be saved: {exc}')


def _saved_library(project, library, associated_ids, query, category):
    section_title('Choose from your saved Furniture Library', f'{len(library)} AVAILABLE PIECES')
    if not library:
        st.markdown(
            '<div class="quiet-empty">Your reusable library is empty. Save a project piece to the library, or add new furniture below.</div>',
            unsafe_allow_html=True,
        )
        return

    visible = [item for item in library if _matches(item, query, category)]
    if not visible:
        st.markdown('<div class="quiet-empty">No saved furniture matches those filters.</div>', unsafe_allow_html=True)
        return
    cards = st.columns(min(3, len(visible)), gap='medium')
    for index, item in enumerate(visible):
        with cards[index % len(cards)]:
            with st.container(border=True):
                _show_furniture_photo(item, f'library-{item["id"]}')
                _furniture_details(item)
                associated = item['id'] in associated_ids
                if associated:
                    st.markdown('<span class="inventory-selected-badge">ALREADY IN THIS ROOM</span>', unsafe_allow_html=True)
                    st.button('Added to this room', disabled=True, key='already_added_' + item['id'])
                elif st.button('Add to project', type='primary', key='add_library_' + item['id'], icon=':material/add:'):
                    store.import_library_item(project['id'], item['id'])
                    st.session_state.pending_notice = f'{item["name"]} added as an independent copy in this room.'
                    st.rerun()
                _edit_library_item(item)


def page_furniture():
    project = active()
    if not project:
        return
    header(
        'PROJECT DESIGN · 03 / 06', 'Furniture & Inventory',
        'Choose saved furniture or add measured pieces for this room. Each project keeps an independent inventory.',
    )
    workflow_steps('Furniture & Inventory')

    project_items = project['furniture']
    library = store.library_items()
    categories = sorted({item.get('category', 'Other') for item in [*project_items, *library]})
    search_col, category_col = st.columns([2, 1])
    query = search_col.text_input('Search furniture', placeholder='Search by name or category', key='inventory_search')
    category = category_col.selectbox('Filter by category', ['All categories', *categories], key='inventory_category')

    associated_ids = {item['source_library_id'] for item in project_items if item.get('source_library_id')}
    _saved_library(project, library, associated_ids, query, category)
    _project_inventory(project, [item for item in project_items if _matches(item, query, category)])
    _add_new_furniture(project)
