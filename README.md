[20261228]
homework.py is a standalone python program with the following functions:
1. connect a Postgres database named erb11.
2. Import arbitrary raw data csv files from the \input folder, for 3 database tables: listings_menu, contacts_contact and chefs_chef.
3. Validate and cleanup those raw data with invalid data such as invalid email address, invalid phone number, invalid date or empty fields.
4. Insert those optimized raw data into the respective tables in the database.
5. Export the 3 tables into csv files in the \output folder.
6. The content of the 3 tables can be viewed in the Django admin CMS. 
