/**
 * Subject E2: replaces App.tsx of the default React Native 0.88.1 template.
 * A TextInput and a FlatList whose state lives in ordinary React state.
 * Nothing else in the generated project is changed.
 */
import React, { useState } from 'react';
import { FlatList, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

const ROWS = Array.from({ length: 200 }, (_, i) => `Row ${i}`);

function App() {
  const [note, setNote] = useState('');
  return (
    <SafeAreaProvider>
      <SafeAreaView style={styles.container}>
        <Text style={styles.title}>Subject form</Text>
        <TextInput
          style={styles.input}
          value={note}
          onChangeText={setNote}
          placeholder="Note"
        />
        <FlatList
          data={ROWS}
          keyExtractor={item => item}
          renderItem={({ item }) => <Text style={styles.row}>{item}</Text>}
        />
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#ffffff' },
  title: { fontSize: 22, padding: 16, color: '#000000' },
  input: {
    borderWidth: 1,
    borderColor: '#888888',
    margin: 16,
    padding: 12,
    fontSize: 18,
    color: '#000000',
  },
  row: { padding: 18, fontSize: 18, color: '#000000' },
});

export default App;
